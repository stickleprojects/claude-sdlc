# Test audit

An audit of every test in the suite, written for Kieron to decide each cut. It only recommends. No test was changed for it (apart from the fixture work and one duplicate removed in PR #405).

Times come from one full run on this branch: `heavy uv run pytest -q -p no:randomly --durations=0`, 2079 passed, 1 skipped, 414.8 s of pytest time (6m54s). Setup, call and teardown are summed. Savings are estimates from those numbers, not measurements. Each section was written by a reviewing agent and every test function has a row.

## Summary

The suite has 92 test files, 1113 test functions and 2080 cases.

| verdict | functions | est. time saved | what it means |
|---|---|---|---|
| keep | 834 | 0 s | rule holder, bug regression, or the only test of a behaviour |
| merge | 119 | about 30 s | one test can carry two; most of the saving is in `tests/test_scenario.py` |
| cheapen | 101 | about 100 s | right test, too much setup: sleeps, repo builds, key generation |
| cut | 33 | under 3 s | impossible inputs, wording greps, duplicates, covered elsewhere |
| unsure | 26 | not estimated | each row says what would settle it |

Main finding: the defensive-test problem is small here. The 33 cuts together save under 3 s. The time is in a few places:

- `tests/test_scenario.py` is 197 s of 409 s (48%).
- `tests/scripts/test_request_review.py` is 48 s, almost all `sleep`.
- Everything else, about 2000 cases, totals roughly 160 s, spread thin. `tests/test_hooks.py` (19 s) and `tests/scripts/test_work_on.py` (15 s) come next.

So cutting tests will not make the suite fast. Cheapening a handful of fixtures and sleeps will.

### Ranked recommendations

1. **`test_scenario.py`: run the 35 `sync_with_gh` report tests as one table on one up-to-date consumer.** Saves about 35 s. They only read the report that `report_settings` prints before the "already up to date" exit, so they need no framework commit. Time one up-to-date sync first.
2. **`test_request_review.py`: default the fixture's `REQUEST_REVIEW_WAIT` to 0.** Only `test_request_review_waits_for_github_to_show_the_push` needs the real 2 s. Saves about 43 s.
3. **`test_scenario.py`: make `framework_history` and `unprefixed_consumer` session-scoped and cloned with `clone_tree`.** Merge `test_the_next_sync_after_the_move_has_nothing_to_move` into `test_an_old_consumer_moves_into_sdlc_in_one_sync`. Saves about 8 s.
4. **`test_scenario.py`: fold the six "project-owned files survive a sync" tests into one sync** (adr, placeholder_words, definition_of_done, declined_feature, review_rules, roadmap). Saves about 7 s.
5. **`test_agent_apps.py`: pass `poll_interval=0.01` to the three `serve_forever` calls.** `shutdown()` waits up to 0.5 s, paid 14 times. Saves about 5.6 s.
6. **`test_review_started.py`: set `SDLC_REVIEW_START_WAIT=0` for the no-run and old-run tests.** Saves about 5.4 s.
7. **`test_delivery_check.py`: copy only `.sdlc`, `evals` and `scripts` once per module, and run the six-quote approval test as one run.** Saves about 5 s.
8. **Session-scoped RSA key for `agent_env`** (used by `test_agent_identity.py`, `test_github_answers.py`, `test_tests_locked.py`). It runs `openssl genrsa 2048` per test. Saves about 5 s.
9. **`test_scenario.py`: merge the REVIEW.md sync group and the two dropped-file tests.** Saves about 5 s.
10. **`test_hooks.py` plan-gate tests: one repo and a branch switch per group, or a template repo copy.** Saves about 3.5 s. Then `test_work_on.py` (seed repo built once, about 3 s) and the two `test_evals_*` consumer builds shared (about 4 s).

Pure cuts worth taking for tidiness, not time: the `script arrives executable` tests on `.sh` files (`make exec-bits` in `make check` covers them), the prompt-wording greps (CLAUDE.md says to test through the rule marker and holder, not the wording), and the usage-error tests for scripts only a workflow calls.

### Before you cut

- Never cut `test_a_tooling_change_runs_end_to_end_in_the_consumer`: it holds `tooling.intent-branch` and `tooling.same-branch`.
- The other `test:` holders kept: `test_the_branch_names_the_change`, `test_the_review_reads_the_earlier_summary_with_mains_copy`, `test_a_line_runs_only_what_it_names_and_leaves_coverage_to_ci`, plus the holders in `test_routing.py` and `test_review_from_main.py`.
- Four tests in `test_pr_title.py` and the release-notes tests pin old release notes against current script text. Ask whether `/sdlc` still replays old notes' upgrade steps.
- The transition tests in `test_review_from_main.py` need `git show 4d840eb` (fails on a shallow clone) and belong to the ADR 0001 migration. Ask whether that workflow is still wanted.
- Seven small files had no timing rows (they run in under 10 ms); they are counted as 0 s.

## Done in PR #405

Kieron approved the cheapen and merge rows. These are built; every cut and unsure row is untouched. Each item is a "cheapen" or "merge" row in the sections below.

| ranked item | what changed | commit |
|---|---|---|
| 2 request_review wait | fixture default `wait=0`; only `test_request_review_waits_for_github_to_show_the_push` passes `wait=2` (file 48 s to 5.6 s) | 21402c2 |
| 1 sync_with_gh table | `sync_with_gh` no longer commits to the framework first: the report prints on an up-to-date sync, so each test keeps its own assertions at a cheaper sync (a table was not needed) | db6781f |
| 5 poll_interval | `serve_forever(poll_interval=0.01)` in `test_agent_apps.py` (6.4 s to 0.7 s) | db6781f |
| 6 review_started wait | env default `WAIT=0`; the waiting test sets 2 (6.6 s to 2.9 s) | db6781f |
| 8 session RSA key | `rsa_keys` session fixture; `agent_env` and `file_keyed` copy from it | db6781f |
| 3 framework_history, unprefixed_consumer | session templates plus `clone_tree`; `test_the_next_sync_after_the_move_has_nothing_to_move` merged into `test_an_old_consumer_moves_into_sdlc_in_one_sync` (all assertions kept) | edafdcd |
| 9 REVIEW.md group | four sync tests merged into two (takes-new + keeps-and-merges; conflict + unmergeable), each assertion kept | 9e8af20 |
| 7 delivery_check | `repo_copy` session template for three tests; the six-quote test is one run with six clauses | 6e1dad7 |
| 10 plan-gate | `plan_repo` is a copy of a session template (`test_hooks.py` 19 s to 10 s) | 05e3413 |
| 10 work_on | `world` clones a session seed repo (15 s to 6.8 s) | b3e2384 |

Not done, and why:
- Item 4 (fold six owned-file survival tests into one sync): after the fixtures above, each of those syncs is an up-to-date sync (about 0.4 s). Folding would couple ADR, placeholder, definition-of-done and roadmap state for under 2 s.
- Shared bug-path/tooling-path consumer: the two builds differ by a `Tooling paths:` line, so they cannot share one build without an extra commit. Saves about 4 s; left.
- Rows that only shrink parametrized cases (clause_check, scenario_needed, eval_runner, fast_path_title, descopes tidy-ups): they drop cases, which the rules forbid for a merge.
- Remaining small cheapen rows (under 0.5 s each) are not built.

## Per-file sections

## tests/test_scenario.py
What it covers: installs the framework into a throwaway consumer repo with sync-sdlc.sh and runs changes, hooks, CI scripts and upgrades through it. Time: 197.3 s. Tests: 108 functions, 124 cases.

Cost notes. The consumer is a session-built template copied per test (clone is cheap, about 0.05 s). The real cost is in the `sync` runs: each costs about 1.2 to 2 s (framework clone, a git commit, one sync). 35 tests (87 s) use `sync_with_gh` only to read the report that `report_settings` prints. That report runs on every sync before the "already up to date" exit (sync-sdlc.sh lines 578-579, exit at 674), so those tests need no framework commit and no changed file: a plain `sync(consumer, snapshot)` of the already-synced consumer prints the same report. They could share one consumer and one fake `gh`, run as one table of (env, expected, absent) rows. Two upgrade fixtures (`framework_history`, `unprefixed_consumer`) rebuild a `git archive` of an old release per test, about 5 s each, though no test changes them.

| test | what it protects | verdict | why |
|---|---|---|---|
| test_sync_installs_framework_owned_files (4.1 s, mostly the session template) | which files a sync installs and which framework-only files it leaves out (#143 #204 #200) | keep | Only test of the install manifest a user hits. Its time is the shared session fixture. Fold the next three cheap file-listing tests into it. |
| test_sync_records_version_and_keeps_consumer_files | .sdlc/version holds the tag and sha, Makefile untouched | merge | Merge into test_sync_installs_framework_owned_files: same consumer, no sync of its own (0.2 s). |
| test_sync_marks_scripts_executable | every synced .sh is 100755 | merge | Merge into test_sync_installs_framework_owned_files (0.05 s). Guards the exec-bit mistake in CLAUDE.md. |
| test_sync_copies_the_frameworks_executable_bit | #79: mode comes from the framework, not the extension; consumer's own scripts untouched | keep | Bug regression (#79). Needs a second sync with core.fileMode false. 1.3 s. |
| test_sync_defaults_to_tag_not_main | a sync with no ref takes the release tag, then reports up to date | keep | Only test of the tag default users hit. 2.2 s (two syncs). |
| test_sync_ref_main_pulls_unreleased | `main` ref pulls unreleased commits | merge | Merge with test_sync_defaults_to_tag_not_main (same unreleased commit: tag sync ignores it, main sync takes it). Saves one fixture and one sync, about 0.9 s. |
| test_sync_takes_new_version_of_files_unchanged_locally | unedited file takes the framework's new version silently | merge | Merge with test_sync_conflict_keeps_both_sides_and_fails: one base sync, then three files (unedited, edited-no-clash, edited-clash), one second sync. Saves about 3 s across the three. |
| test_sync_keeps_local_edits_and_merges_framework_changes | a local edit and a framework edit to different lines merge | merge | Same as above; use a second framework file for this case. |
| test_sync_keeps_local_edits_the_framework_did_not_change | an edited file the framework didn't touch stays | merge | Merge with test_sync_keeps_files_the_consumer_added: both are "the sync leaves consumer content alone". |
| test_sync_conflict_keeps_both_sides_and_fails | conflict markers, exit 1, rest staged | keep | The only test of the conflict path (4.7 s, the most expensive plain sync test; check why, it prints more than the others). Carry the two merged cases above. |
| test_sync_unmergeable_file_is_left_alone_with_new_version_beside_it | binary clash writes .sdlc-new, exit 1 | keep | Only test of the sidecar path. Could share the conflict test's second sync with a second clashing file; 2.0 s saved if so, but the two exits are both 1, so assert both outputs. Call it merge if wanted. |
| test_first_sync_never_overwrites_a_file_the_consumer_has | first install into a repo with its own sdlc-ci.yml | keep | Only test of the first-install clash. Builds its own skeleton repo (1.4 s). |
| test_sync_refuses_dirty_tree | dirty tree stops the sync | keep | Only test of the dirty-tree guard. 0.15 s. |
| test_change_lifecycle_in_consumer | make check, new-change, validate, status, broken intent fails | keep | Core path through the synced CLI. 0.7 s. The make check call (consumer's no-op) adds little; keep. |
| test_change_file_in_consumer | change.toml create, validate title, sync-changes FIX, next OPEN (#272) | keep | Regression for #272 through the consumer. 1.05 s. |
| test_bug_change_in_consumer | TYPE=bug makes bug.md, no intent.md | merge | Merge into test_change_lifecycle_in_consumer (second new-change in the same consumer). 0.5 s. |
| test_build_plan_in_consumer | build.md validates, open questions block approval, status progress | keep | Only consumer test of build.md. 0.8 s. |
| test_plan_descopes_in_consumer | template plan fails until Descopes filled, entry needs approval (#95) | keep | Rule-adjacent, regression #95. 0.7 s. Note: `template` reassigned at line 340 is never written back (dead line); harmless. |
| test_definition_of_done_in_consumer | consumer's own definition-of-done adds a kind; sync leaves it (#95) | merge | The closing sync can fold into a single "project-owned files survive a sync" test (see test_a_consumers_review_rules_survive_the_sync). The validate half stays. 1.9 s. |
| test_adr_in_consumer | ADRs validated, sync keeps them | merge | Same fold: its sync step goes into the shared survive-a-sync test; validate half stays. 1.9 s. |
| test_placeholder_words_in_consumer | .sdlc.toml placeholder override, sync leaves it | merge | Same fold. 3.0 s (the dearest of the group; two make validate plus a sync). |
| test_hooks_guard_the_consumer | production-gate and protect-paths hooks run from the consumer | merge | Overlaps test_a_projects_hook_runs_after_the_framework... and test_the_plan_gate_guards_the_consumer, which go through dispatch.sh. One hooks-in-consumer test would do. 0.2 s. |
| test_sync_keeps_files_the_consumer_added | consumer's own workflow and skill survive | merge | Fold into the survive-a-sync test with the other project-owned files. 1.2 s. |
| test_sync_removes_files_the_framework_dropped | dropped framework file is removed and unlisted | merge | Merge with test_sync_keeps_a_dropped_file_the_consumer_changed: drop two files in one sync, edit one. Saves about 1.5 s. |
| test_sync_keeps_a_dropped_file_the_consumer_changed | a dropped but edited file is kept and reported | keep | Carries the merged pair. Only test of the "kept" report (also hit by test_an_upgrade_renames...). |
| test_sync_reports_make_targets_the_consumer_lacks | missing stack-contract and optional targets are named | merge | Merge with test_sync_names_no_deploy_targets...: its first sync (`before`) makes the same assertions. 1.2 s. |
| test_sync_names_no_deploy_targets_when_claude_md_says_there_are_none | #234: `Deploy targets: none` hides deploy-* lines | keep | Bug regression #234. Carries the merge. 2.35 s. |
| test_sync_asks_for_the_include_and_names_targets_it_replaces | missing include line and shadowed targets reported | cheapen | Right, but could run on the unchanged consumer (no framework commit needed, report runs anyway). Saves about 0.4 s. Could also join the targets test as a third Makefile edit. |
| test_sdlc_files_lists_what_was_installed | .sdlc/files lists installed files, excludes framework-only | merge | Merge into test_sync_installs_framework_owned_files (0.05 s). |
| test_sync_overwrites_files_in_place | same inode after sync (NTFS .fuse_hidden bug) | keep | Regression test for the in-place overwrite bug. Could share its sync with test_sync_ref_main_pulls_unreleased. 1.3 s. |
| test_a_new_framework_file_arrives_in_the_same_sync | a new manifest path arrives in the same sync via the new script | keep | Only test of the self-replace handover. 1.3 s. |
| test_sync_lists_every_secret_and_variable_the_workflows_use | every `secrets.X` / `vars.X` in a workflow is listed in sync-sdlc.sh | keep | Not in times.json (no cases fixture; pure file reading, near 0 s). Guards a drift users hit as a missing warning. |
| test_sync_reports_missing_required_secret_and_optional_app | no secrets: MISSING required, optional App not set (#80) | cheapen | One of 35 gh tests. Run it on the unchanged consumer with no framework commit. Part of the table below. 1.8 s. |
| test_sync_reports_each_half_of_the_app (5 cases) | #82 #377: each App half-set state gives the right warning or error | cheapen | 9.2 s for 5 cases. Same cheaper route; the 5 cases are already a table. |
| test_sync_says_nothing_of_the_slug_when_the_key_cant_be_read | forbidden secrets: slug note not guessed | cheapen | Fold into the table; same route. 1.3 s. |
| test_sync_is_quiet_when_everything_is_set | everything set: no report | merge | Merge with test_sync_is_quiet_when_main_qualifies_for_auto_merge, test_sync_counts_org_level_secrets_and_variables, test_sync_is_quiet_when_dependabot_has_the_token, test_sync_is_quiet_when_the_allowlist_has_every_action: all assert "secrets and variables" not in out with different happy inputs. One quiet case each as table rows. 1.3 s. |
| test_sync_reports_a_public_repo_the_review_cant_start_on (4 cases) | #352: public repo with no event policy is an ERROR | cheapen | 6.0 s for 4 cases. Same cheaper route. The "private needs none" and "allowed" cases are quiet-cases, fine as rows. |
| test_sync_says_when_it_cant_read_secrets | unreadable secrets: "not checked", never "missing" | cheapen | Fold into the table. 1.9 s. |
| test_sync_skips_the_check_without_gh_login | gh not logged in: no report | cheapen | Fold into the table. 1.4 s. |
| test_sync_counts_org_level_secrets_and_variables | token from the org is not missing (review on #84) | merge | See test_sync_is_quiet_when_everything_is_set (a row of the same table). 2.3 s. |
| test_sync_says_when_it_cant_read_org_secrets | forbidden org secrets: not checked | cheapen | Fold into the table. 1.5 s. |
| test_sync_warns_when_a_public_repo_runs_fork_prs_on_the_runner_without_approval (2 cases) | #126 fork-PR approval warning | cheapen | 2.5 s for 2 cases; table rows. The assertion that self-hosted-runner.md is a file is a synced-file check, not a report check: move it to the install test. |
| test_sync_is_quiet_when_every_fork_pr_needs_approval | strict fork policy: quiet | cheapen | Table row. 1.3 s. |
| test_sync_skips_the_fork_check_on_a_private_repo | private repo skips fork check | cheapen | Table row. 1.3 s. |
| test_sync_says_when_it_cant_read_the_fork_approval_policy | unreadable policy: not checked | cheapen | Table row. 1.35 s. |
| test_sync_warns_when_only_the_heavy_runner_is_set_on_a_public_repo | #222 SDLC_RUNNER_HEAVY warning | cheapen | Table row; the bug regression stays. 1.6 s. |
| test_sync_says_nothing_about_the_runner_when_sdlc_runner_is_unset | no runner var: silent | cheapen | Table row. 2.3 s. |
| test_sync_names_an_action_the_allowlist_leaves_out | #157: allowlist missing upload-artifact is an ERROR | cheapen | Bug regression #157; table row. 1.5 s. |
| test_sync_is_quiet_when_the_allowlist_has_every_action (3 cases) | exact, wider and `*` patterns all count | cheapen | 5.6 s for 3 cases. The `wider` and `everything` cases test the pattern matcher; keep them, but one consumer. Merge the quiet idea with test_sync_is_quiet_when_everything_is_set. |
| test_sync_counts_github_owned_actions_when_allowed | github_owned_allowed counts for actions/* | cheapen | Table row. 1.3 s. |
| test_sync_says_local_only_blocks_every_framework_action | local_only blocks everything | cheapen | Table row. 1.3 s. |
| test_sync_says_when_it_cant_read_the_allowlist | selected list unreadable: not checked, still names actions | cheapen | Table row. 1.3 s. |
| test_sync_says_when_it_cant_read_the_actions_setting | permissions unreadable: not checked, no ERROR | cheapen | Table row. 1.4 s. |
| test_sync_warns_when_dependabot_is_reviewed_without_its_own_token (3 cases) | #142: Dependabot named but no Dependabot secret | cheapen | 5.5 s for 3 cases. Three name spellings go through one grep in the script; two cases (`dependabot`, `dependabot[bot]`) would do, but the spelling is user input, so keep all three as rows. |
| test_sync_is_quiet_when_dependabot_has_the_token | token present: quiet | merge | Quiet case; see test_sync_is_quiet_when_everything_is_set. 1.6 s. |
| test_sync_skips_the_dependabot_check_for_other_bots (3 cases) | other bot names, or empty, skip the Dependabot check | cheapen | 5.1 s. The `dependabot-preview-ish` and empty cases cover the matcher's edge; table rows. Unsure the third (empty) case differs from test_sync_says_nothing_about_bots_when_the_variable_is_unset; check by grepping the script's branch at line 445. |
| test_sync_says_when_it_cant_read_the_bots_or_dependabot_secrets | unreadable bots variable: not checked | cheapen | Table row. 1.3 s. |
| test_sync_says_when_it_cant_read_dependabot_secrets | forbidden Dependabot secrets: not checked | cheapen | Table row. 1.3 s. |
| test_sync_says_nothing_about_bots_when_the_variable_is_unset | var unset: silent | cheapen | Table row. 1.6 s. |
| test_sync_installs_auto_merge_and_is_quiet_when_not_opted_in | auto-merge.sh synced 100755; no warning when not opted in | merge | The 100755 half duplicates test_sync_marks_scripts_executable (all .sh). The quiet half is a table row. Cut the sync_with_gh call. 1.55 s. |
| test_sync_installs_the_job_that_offers_every_new_pr_to_auto_merge | #384: review workflow has an auto-merge job, never for forks | cheapen | Reads the consumer's synced workflow file; the `sync_with_gh` call changes nothing it reads (the consumer template already holds the file). Drop the sync: 1.95 s down to about 0.1 s. Keep the assertions. |
| test_sync_warns_when_main_no_longer_qualifies_for_auto_merge | #89: protection not qualifying gives WARNING and ERROR | cheapen | Table row. 2.6 s. |
| test_sync_is_quiet_when_main_qualifies_for_auto_merge | qualifying protection: quiet | merge | See test_sync_is_quiet_when_everything_is_set. 1.6 s. |
| test_sync_says_when_it_cant_check_auto_merge | no protection readable: not checked | cheapen | Table row. 2.9 s. |
| test_sync_folds_what_only_an_admin_can_read_into_one_line | #234: needs-admin lines folded into one | keep | Bug regression #234; single-line assertion needs two vars set at once, so a separate row. 2.0 s. |
| test_numbered_criteria_fail_on_the_consumer_spec_pr | #90 numbered criteria fail validate; scope.md synced | keep | Regression #90. 0.7 s. |
| test_clause_check_in_consumer | #47 clauses target and clause-check dry run | keep | Only consumer test of the clauses target. 0.7 s. |
| test_clause_check_finds_the_changed_specs_and_plans_in_consumer | review's --changed-since mode with branches and an unreadable spec | keep | Only test of that mode through git history. 1.1 s. |
| test_delivery_check_in_consumer | #106 stage build reads build.md | merge | Overlaps test_clause_check_in_consumer (same `make clauses` plus a dry run of clause-check.sh). Same consumer, two fixtures. 0.5 s. |
| test_delivery_check_reads_approvals_from_a_change_named_by_number | #109: `--stage build 0001` finds changes/0001-* | keep | Bug regression #109 (review). Fake `claude` binary; 0.4 s. |
| test_readable_requirements_hold_new_specs_and_leave_merged_ones | v0.9.0 rule: new specs need `- R<n>.`; merged ones stay valid | keep | Breaking-rule regression. 0.5 s. |
| test_request_review_arrives_with_the_sync | #105 #287: request-review.sh installed, runnable, `--again` usage | cut | The X_OK and manifest checks are covered by test_sync_marks_scripts_executable and test_sdlc_files_lists_what_was_installed; the usage line by tests/scripts/test_request_review.py (47 s file, `[--again] <pr-number>` usage). The skill-text grep checks wording. 0.05 s, so the saving is nil; cut only for tidiness. Mark unsure if the `--again` skill-text check matters to Kieron. |
| test_spec_pending_skips_a_withdrawn_change_in_the_consumer | #286: synced spec-pr.sh reads the synced CLI's withdrawn | keep | Bug regression #286. Unit test in tests/scripts/test_spec_pr.py runs it in this repo; this one proves the synced pair. 0.4 s. |
| test_sync_reports_the_repos_own_scripts_that_arent_executable | #101: a consumer's own non-exec script is reported, not changed | keep | Regression #101 finding 10. 1.8 s. |
| test_sync_is_quiet_when_the_repos_scripts_are_executable | no own scripts: no report | merge | Merge into test_sync_ref_main_pulls_unreleased (assert the string is absent from its stdout). Saves a whole sync, 1.55 s. |
| test_sync_says_nothing_about_auto_merge_when_it_is_off (3 cases) | #101 finding 7: `off`/`OFF`/empty is off | cheapen | 6.0 s for 3 cases. `OFF` and empty exercise the script's case-folding (auto-merge.sh THE RULE); table rows on the unchanged consumer. |
| test_sync_still_checks_auto_merge_when_its_value_cant_be_read | unreadable value still checks protection | cheapen | Table row. 2.7 s. |
| test_next_shows_a_merged_small_build_as_done_in_consumer | #122: small build's merge read from history | keep | Regression #122. 0.7 s. |
| test_next_shows_a_merged_fast_path_bug_as_done_in_consumer | #148 #160: fast-path bug shown done | keep | Regression #148 #160. 0.5 s. |
| test_stale_review_and_title_checks_arrive_with_the_sync | #46: four scripts runnable, title check works from the consumer | merge | X_OK check duplicates test_sync_marks_scripts_executable; the title cases are covered by tests/scripts/test_pr_title.py. 0.16 s; fold into one "synced scripts run in the consumer" smoke test. |
| test_a_consumers_review_rules_survive_the_sync | docs/review-rules.md survives a sync | merge | Carries the fold of project-owned-file survivals (see test_adr_in_consumer, test_placeholder_words_in_consumer, test_definition_of_done_in_consumer, test_a_declined_feature_survives_a_sync, test_a_consumer_adopts_a_roadmap_and_validate_checks_it, test_sync_keeps_files_the_consumer_added). One sync with all those files present saves about 5 syncs (about 7 s). |
| test_a_consumer_adopts_a_roadmap_and_validate_checks_it | #81 roadmap check; sync leaves the roadmap | keep | Regression #81 (validate half). Its final sync folds into the survive-a-sync test. 2.3 s. |
| test_an_old_consumer_moves_into_sdlc_in_one_sync | #133: v0.10.1 consumer moves into .sdlc/ keeping edits; upgrade steps list (#20) | keep | Only test of the old-layout migration. 7.1 s, of which about 5 s is the `framework_history` / `old_consumer` fixtures. Make those session-scoped plus clone_tree (nothing mutates them: the sync reads the source) to save about 5 s per extra user. |
| test_the_next_sync_after_the_move_has_nothing_to_move | second sync after the move is quiet | merge | Merge into test_an_old_consumer_moves_into_sdlc_in_one_sync (it repeats the first sync, 10.5 s). Saves about 6 s. |
| test_a_projects_override_shapes_new_changes_and_the_sync_flags_it | #133: .sdlc-local overrides, sync flags a renamed block, validate catches it | keep | Regression #133. 2.7 s. |
| test_a_projects_hook_runs_after_the_framework_through_the_settings_it_already_has | project hooks via hooks.tsv without editing settings | keep | Only consumer test of hooks.tsv. 0.13 s. |
| test_a_first_install_has_no_upgrade_to_do | fresh install has no upgrade-pending.md | merge | Merge into test_sync_installs_framework_owned_files (just an exists check plus a validate). 0.26 s. |
| test_an_upgrade_runs_new_releases_scripts_and_lists_their_steps | #20: migration scripts run, steps listed, validate blocks until done | keep | Regression #20. 2.2 s. |
| test_an_unfinished_upgrade_keeps_its_steps_when_the_next_sync_adds_more | pending steps accumulate across syncs | keep | Only test of accumulation. 2.9 s. |
| test_a_failed_upgrade_script_stops_the_sync_with_the_rest_staged | failing migration: exit 1, rest staged | keep | Only test of the failure path. 2.2 s. |
| test_an_upgrade_from_an_unknown_commit_counts_from_its_release_tag | unknown sha falls back to the release tag | keep | Only test of that fallback. 2.5 s. |
| test_an_upgrade_renames_the_frameworks_commands_agent_and_workflows | #23: v0.11.1 to the sdlc- prefix renames; edited ci.yml kept | keep | Regression #23. 4.9 s, about 3 s of it the per-test `unprefixed_consumer` fixture. |
| test_the_v0_12_0_upgrade_steps_search_finds_the_old_names | the git grep in v0.12.0's release notes finds old names, not paths | cheapen | Needs only the `unprefixed_consumer` fixture, which costs about 1.9 s: build it once per session with clone_tree, or merge into the previous test (same consumer after sync). Saves about 1.7 s. |
| test_a_declined_feature_survives_a_sync | #74: .sdlc.toml decline survives a sync | merge | Folds into the survive-a-sync test. 1.9 s. |
| test_the_plan_gate_guards_the_consumer | #44: plan gate through the synced dispatcher | keep | Regression #44 (also guards tests/scripts/test_plan_first.py's script path). 0.7 s. |
| test_ci_holds_the_plan_rule_in_the_consumer | #44: check-plan-first.sh fails without a plan | merge | Overlaps tests/scripts/test_plan_first.py and test_a_tooling_change_runs_end_to_end_in_the_consumer (both run check-plan-first.sh in a consumer). 0.76 s. |
| test_bug_path_full_turns_the_fast_path_off_in_the_consumer | #160: `Bug path: full` honoured | merge | Already covered by tests/scripts/test_plan_first.py (line 104, three spellings). The consumer case adds only layout. Candidate cut, 0.8 s. Unsure: confirm the consumer path adds nothing by running the unit test with SDLC paths unchanged. |
| test_a_fast_path_fix_title_passes_in_the_consumer | #154: fix(slug) title for bug fast path | cut | tests/scripts/test_fast_path_title.py covers the same title cases (line 11). 0.2 s, no real saving. |
| test_a_fast_path_bugs_tests_come_first_in_the_consumer | #340: check-tests-first.sh reads the branch log | keep | Regression #340; also unit-tested in tests/scripts/test_check_tests_first.py but this reads real git log. 0.2 s. |
| test_a_tooling_change_runs_end_to_end_in_the_consumer | #221 tooling path end to end | keep | Rule holder for `tooling.intent-branch` and `tooling.same-branch` (rules.md). Never cut. 2.4 s. |
| test_the_pr_check_target_reaches_the_consumer | #244: pr-check-target.sh reads the consumer's Makefile | merge | Merge with test_a_docs_only_pr_runs_validate_in_the_consumer (same script, same `blank` env, same consumer). Also tests/scripts/test_pr_check_target.py covers the exec bit and logic. 0.11 s. |
| test_a_docs_only_pr_runs_validate_in_the_consumer | #343: docs-only merge picks make validate | keep | Regression #343 and it carries the merge above. 0.2 s. |
| test_the_local_check_reaches_the_consumer | #253: local-check target and `Local check:` validated | keep | Regression #253; tests/scripts/test_local_check.py holds the logic, this proves the synced sdlc.mk target. 0.47 s. |
| test_validate_names_the_rule_that_hides_a_build_skill_override | #254: gitignore `build/` hides the override | keep | Regression #254. tests/test_resolve.py:242 checks the message text; this runs the real git check-ignore. 0.4 s. |
| test_the_main_docs_only_check_reaches_the_consumer | #240: main-docs-only.sh in the consumer's history | merge | Duplicates tests/scripts/test_main_docs_only.py; the unique bit (exec bit) is covered by test_sync_marks_scripts_executable. 0.15 s. |
| test_the_descope_check_reaches_the_consumer | #132: workflow and scripts synced, usage line | merge | Exec bits covered by test_sync_marks_scripts_executable; usage line covered by tests/scripts/test_descopes.py. Fold the workflow-exists check into the install test. 0.1 s. |
| test_check_after_review_reaches_the_consumer | #163: workflow, gate script, ci.yml expression | merge | Same: tests/test_check_after_review.py holds the gate logic and workflow expression (line 524). 0.11 s. |
| test_a_consumer_syncs_across_the_stub_move_and_keeps_its_edits | #205: stubs moved to .sdlc/claude/; a consumer's edited stub merges | keep | Regression #205. 5.1 s; it makes three framework commits and two syncs. Unavoidable, but its `framework_snapshot` mutations (git mv, rewrite sync script) are the setup cost. |

Count check: 108 rows above (grep -c of test functions is 108).

Savings if every recommendation here is taken: ~55 s (basis: times.json sums). Breakdown: the 35 gh-report tests (87 s) run as one table on one unchanged consumer, about 12 to 15 s total, so about 35 s saved (the estimate assumes the up-to-date sync costs about 0.4 s; time one before committing to it); old-consumer and prefix fixtures built once, plus merging test_the_next_sync_after_the_move_has_nothing_to_move, about 8 s; the survive-a-sync fold, the REVIEW.md merge/conflict group and the two dropped-file tests, about 12 s; the thin "reaches the consumer" duplicates, about 1 s.

# Audit B: hooks, routing, roadmap, resolve, agent apps, change file, check-after-review

Rules.md has one `test:` holder in these files: `routing.entry-skills` -> `test_routing_lists_exactly_the_entry_and_internal_skills`. The hook tests are named by the rows `review.never-approves`, `build.merge-never-rebase`, `build.failing-test-locked`, `build.plan-approved`, `plan.no-code-from-dialog`, `plan.no-code-before-merge`, `intent.slug-has-number`, `intent.one-stage`, `intent.fast-path-branch` (their holders are the hook scripts, so the tests are the only proof the hooks work). "Rule's holder" below means that.

Cost note for the whole of tests/test_hooks.py: every `plan_gate` test builds its own git repo through the `plan_repo` fixture (about 8 git calls, 0.1 to 0.2 s each time, 30 or so cases). A copy of one template repo (shutil.copytree of a prebuilt directory, or a module-scoped fixture that each test copies) would cost a fraction of that. That is a cheaper fix than merging and is not counted twice below.

## tests/test_hooks.py
What it covers: the guardrail hooks (production gate, protect-paths, plan gate, format, dispatcher) fed JSON on stdin, most of them in a throwaway git repo. Time: 19.4 s. Tests: 37 functions, 194 cases.

| test | what it protects | verdict | why |
|---|---|---|---|
| test_production_gate (99 cases) | The Bash gate blocks make deploy-prod, pushes to main and force pushes however they are disguised, and lets mentions through (#78, #86, #88) | keep | Rule's holder (review.never-approves, build.merge-never-rebase) and a regression table: each "Review round N" row is a past bypass. About 0.05 s a case (one bash+jq process), 5.1 s in all. Cases cannot be trimmed without reading the gate's regexes, so none are marked cut. |
| test_protect_paths (12 cases) | Settings, hooks, lockfiles, .env and .git are blocked; tests lock under SDLC_LOCK_TESTS | keep | Rule's holder (build.failing-test-locked); the only test of the path list a user hits. 0.23 s. |
| test_protect_paths_reads_notebook_path | NotebookEdit's notebook_path is read | keep | The only test of the notebook_path branch in protect-paths.sh. 0.05 s. |
| test_protect_paths_ignores_tools_without_a_path | An empty tool_input is let through | cut | Impossible input: hooks.tsv sends protect-paths.sh only Edit/Write/MultiEdit/NotebookEdit, which always carry a path. Saves under 0.1 s, so only worth it for tidiness. |
| test_format_hook_never_fails | format.sh exits 0 for a missing file | unsure | format.sh exits 0 on `! -f "$path"` and swallows make's failure, so this is the "never blocks an edit" promise. PostToolUse runs after the file is written, so a missing file should not happen. Settle by deciding whether the never-fail promise needs a test. |
| test_agent_cannot_merge_or_approve (19 cases) | gh pr merge, approve and the merge/review APIs are blocked; auto-merge.sh and comments are not | keep | Rule's holder (review.never-approves). 0.76 s. |
| test_agent_cannot_write_an_approval_into_a_review_thread (9 cases) | The approval token cannot be written into a review thread (#356) | keep | Bug regression (#356) and rule's holder. 0.44 s. |
| test_an_approval_in_a_body_file_is_caught_too (3 cases) | The same via `-F body=@file`, `--field`, `--input` (#356) | keep | Bug regression (#356). 0.36 s. Could be 3 hook calls in one case; saves about 0.2 s. |
| test_protect_paths_locks_a_bug_fixes_tests_after_its_failing_test | A bug fix's committed failing test locks its files | keep | Rule's holder (build.failing-test-locked). 0.3 s; the git repo is needed. |
| test_settings_only_call_the_dispatcher | Every settings.json hook calls dispatch.sh and nothing else (#133) | keep | The only test of the settings contract that CLAUDE.md relies on. 0.01 s. |
| test_every_row_of_the_table_runs_an_executable_for_an_event_settings_send | Each hooks.tsv row names an executable file and an event settings sends | keep | The only test of the exec bit and the event name of a hook row (CLAUDE.md "Known mistakes"). 0.05 s. |
| test_the_dispatcher_routes_by_event_and_tool (6 cases) | The dispatcher runs the right hook per event and tool | keep | Only test of the tool-matcher regexes in hooks.tsv. 0.48 s (one bash process per case). |
| test_a_projects_hooks_run_after_the_framework_and_cant_unblock | .sdlc-local rows run after the framework's and cannot unblock | merge | Same `project_with_local_hooks` setup as test_a_projects_hook_can_block_and_a_failing_one_doesnt; one project, both rows, one test. Saves about 0.15 s. |
| test_a_projects_hook_can_block_and_a_failing_one_doesnt | A local hook can block; a broken one is reported, not a block | merge | Merge with the test above (same fixture and dispatcher). |
| test_plan_gate_blocks_code_until_the_plan_is_committed (3 cases) | Code on build/plan/fix branches waits for a committed plan.md | cheapen | Rule's holder (build.plan-approved, plan.no-code-before-merge). The three prefixes can be one test that switches branch in one repo (`switch -C`). 1.6 s -> about 0.6 s. |
| test_plan_gate_holds_a_milestone_branch_like_its_build_branch | build/0003-x-m7 is held like build/0003-x (#395) | keep | Bug regression (#395). 0.4 s. |
| test_plan_gate_reads_the_branch_not_a_stale_sdlc_change | A stale SDLC_CHANGE does not beat the branch (#395) | keep | Bug regression (#395). 0.34 s. |
| test_plan_gate_always_allows_the_artifacts_and_docs (5 cases) | changes/, docs/ and top-level .md stay editable on main and plan branches | cheapen | Rule's holder (intent.one-stage). Loop the five paths inside one test with one repo. 0.65 s -> about 0.2 s. |
| test_plan_gate_allows_paths_outside_the_repo | A file outside any repo is allowed | keep | Only test of the not-in-a-repo case; 0.05 s. The `plan_repo` fixture is not needed for this one: a bare tmp_path would do (saves about 0.1 s). |
| test_plan_gate_blocks_code_on_main | Code on main is blocked with "Start a branch first" | keep | Rule's holder (plan.no-code-from-dialog). 0.27 s. |
| test_plan_gate_finds_main_without_origin_head | main is found with no origin/HEAD, and as master | keep | Only test of the main-branch lookup fallbacks. 0.19 s. |
| test_plan_gate_leaves_maintenance_branches_alone (3 cases) | chore/, fix/ and docs/ branches with no change are not gated | merge | Same assertion as test_plan_gate_leaves_unnumbered_branches_with_no_change_alone (code allowed on a branch that names no change). Fold both into one test that loops 6 branches in one repo. Both together: 1.1 s -> about 0.35 s. |
| test_plan_gate_reads_the_change_from_the_worktree_or_sdlc_change | The worktree's folder name or SDLC_CHANGE names the change | keep | Rule's holder (intent.slug-has-number). 0.37 s. |
| test_plan_gate_reads_the_change_from_a_worktree_named_by_its_number | A worktree named 0003 maps to its change (#279) | keep | Bug regression (#279). 0.21 s. |
| test_plan_gate_reads_the_branch_of_the_worktree_the_file_is_in (2 cases) | The branch of the worktree that holds the file decides (#260) | keep | Bug regression (#260). 0.78 s. |
| test_plan_gate_resolves_symlinks_and_dots_in_the_path | Symlinks and `..` in the path are resolved | merge | Its `changes/../src/x.py` check is the same logic as test_plan_gate_resolves_dots_below_a_folder_that_doesnt_exist (#270), which also does dots over a real symlink. Fold the symlink assertions into that test. Saves about 0.15 s. |
| test_plan_gate_resolves_dots_below_a_folder_that_doesnt_exist | `..` below a missing folder is resolved (#270) | keep | Bug regression (#270). 0.78 s; the main place to fold the one above and test_plan_gate_leaves_a_file_in_another_repo_alone into. |
| test_plan_gate_bug_fast_path_works_in_a_worktree (2 cases) | The bug fast path decides by the worktree's branch (#148) | keep | Rule's holder (intent.fast-path-branch) and bug regression (#148). 0.88 s. |
| test_plan_gate_leaves_a_file_in_another_repo_alone | A file in a different repo on main is allowed | merge | Last assertion of test_plan_gate_resolves_dots_below_a_folder_that_doesnt_exist (the `notes` repo) already does this. Saves about 0.1 s. |
| test_plan_gate_before_the_spec_points_to_the_next_step | The block message says /sdlc-next before a spec exists | keep | Only test of that message a user reads. 0.11 s. |
| test_plan_gate_lets_a_small_bug_be_fixed_without_a_plan | bug.md plus a committed spec.md opens code on build/<slug> (#148) | merge | Same ladder (no spec, spec uncommitted, committed, plan/ branch) as test_plan_gate_bug_fast_path_works_in_a_worktree, which adds the worktree. Make the in-place checkout a third case of that test. Saves about 0.45 s. |
| test_plan_gate_blocks_a_change_branch_without_its_number (4 cases) | build/x, plan/x, spec/x, bug/x without a number are blocked (#185) | cheapen | Bug regression (#185) and rule's holder (intent.slug-has-number). Loop the four prefixes in one repo. 1.2 s -> about 0.35 s. |
| test_plan_gate_leaves_unnumbered_branches_with_no_change_alone (3 cases) | build/y, build/x-more, fix/x with no change folder are allowed | merge | See test_plan_gate_leaves_maintenance_branches_alone. |
| test_plan_gate_is_not_a_fast_path_for_a_feature | spec.md with no bug.md on build/0003-x is still blocked | cut | Duplicate: the first assertion of test_plan_gate_blocks_code_until_the_plan_is_committed is the same repo (spec.md, no bug.md) on build/0003-x and expects 2. Saves 0.26 s. |
| test_plan_gate_can_be_turned_off_and_skips_a_detached_head | SDLC_PLAN_GATE=0 and a detached HEAD let edits through | keep | Only test of the off switch and detached HEAD, both of which users meet. 0.19 s. |
| test_plan_gate_reads_notebook_path_and_ignores_tools_without_one | plan-gate reads notebook_path; empty tool_input passes | cheapen | Keep the notebook half (only test of it). Drop the `{"tool_input": {}}` half: hooks.tsv only sends tools that carry a path. Saves under 0.1 s. |
| test_the_dispatcher_runs_the_plan_gate | The dispatcher actually calls plan-gate.sh | merge | The table test (test_every_row_of_the_table...) already proves plan-gate.sh has a row and is executable; this copies the hooks into a repo (0.48 s) to prove it once more. Add one plan-gate edit to test_a_projects_hooks_run_after_the_framework_and_cant_unblock instead (same `project_with_local_hooks` setup). Saves about 0.35 s. |

Savings if every recommendation here is taken: ~4.5 s (basis: plan-gate loops 0.5+1.0+0.85, branch merges 0.7, small-bug merge 0.45, cut feature test 0.26, dispatcher/local-hook merges 0.5, symlink/other-repo folds 0.25). A template repo for `plan_repo` could take a further 2 to 3 s on top.

## tests/test_routing.py
What it covers: `make next` routing (sdlc.routing.steps) for each stage, out-of-date artifacts, merge detection, fast-path bugs and tooling changes, plus the entry/internal skill stubs. Time: 4.5 s. Tests: 37 functions, 62 cases.

| test | what it protects | verdict | why |
|---|---|---|---|
| test_each_stage_points_at_the_next_skill (3 cases) | Intent->spec, spec->plan, plan->build routing | keep | The only test of the basic route that /sdlc-next shows. No git. |
| test_a_bug_routes_like_an_intent | A bug.md routes to sdlc-spec | keep | Only test of the bug first stage. |
| test_build_plan_states | build.md states route to approve, build or pr | keep | Only test of build.md routing. |
| test_a_build_plan_on_main_saying_pr_open_means_merged | build.md "PR open" on main means done | keep | Only test of that case; one git repo (about 0.1 s). |
| test_ref_reads_what_is_merged_not_the_working_tree | `--ref HEAD` ignores uncommitted files | keep | Only test of ref reading. |
| test_one_change_by_number_or_slug | `make next 0002` and unknown number exit codes | keep | CLI a user hits. |
| test_internal_skills_are_hidden (5 cases) | Internal stubs say user-invocable: false | keep | Only test of the hidden flag; each is a file read. |
| test_entry_skills_are_visible_and_route (6 cases) | Entry stubs are visible and their body mentions routing | keep | Only test of entry visibility. The `"routing" in body` check is a wording test, but it is cheap and wiring-like. |
| test_routing_lists_exactly_the_entry_and_internal_skills | Skill folders are exactly the six entry plus five internal | keep | Rule's holder (routing.entry-skills). |
| test_each_skill_is_named_as_a_framework_command (11 cases) | Each stub is named sdlc-<name> and calls resolve.sh (#23) | keep | Bug regression (#23). File reads, no cost. |
| test_routing_names_skills_that_exist | Each skill name in routing.py exists as a stub | keep | Only test that /sdlc-next never invokes a missing skill. (The `tmp_path` argument is unused.) |
| test_in_order_nothing_is_out_of_date | intent, spec, plan in order routes to build | keep | Baseline for the out-of-date tests; two other tests would silently pass without it. Could be dropped if test_a_spec_amended_after_the_plan... asserted it first, but it is 0.1 s. |
| test_a_spec_amended_after_the_plan_sends_it_back_to_plan | Amending the spec after the plan goes back to plan (#65) | keep | Only test of that, plus the "confirm the plan" cure. |
| test_an_amended_intent_sends_it_back_to_the_spec | Amending the intent goes back to spec | keep | Only test of that route. |
| test_a_roadmap_move_does_not_make_the_spec_out_of_date (10 cases) | Roadmap-only edits do not stale the spec (#280) | keep | Bug regression (#280). 0.77 s; the 2 file names x 5 edits could be 1 file name x 5 edits plus one bug.md case (about 0.35 s saved), but the second name is the real variant. |
| test_any_other_intent_edit_makes_the_spec_out_of_date (8 cases) | Any non-roadmap intent edit stales the spec (#280) | keep | Counterpart of the test above, the same ruleset. 0.83 s. |
| test_a_kind_line_is_a_change | A `Kind:` line counts as a real edit | merge | It is one more row for test_any_other_intent_edit_makes_the_spec_out_of_date (`Milestone: M1` -> `Milestone: M1\nKind: tooling`). Saves about 0.1 s. |
| test_a_roadmap_move_after_a_real_edit_still_counts | A roadmap move does not hide an earlier real edit | keep | Only test of mixed history. |
| test_an_intent_that_cannot_be_compared_counts_as_changed | An intent committed after the spec counts as changed | keep | Only test of the no-comparison fallback; cheap. |
| test_a_roadmap_line_in_a_spec_is_not_exempt | The roadmap exemption applies to intents only, not to specs | keep | Only test of that limit. |
| test_a_build_in_progress_goes_out_of_date_when_the_plan_changes | An approved build.md goes stale when plan.md changes | keep | Only test of that case. |
| test_a_merged_build_stays_done_when_the_spec_changes_later | A merged build (build.md PR open) stays done after a later spec edit | merge | Same shape as test_a_merged_small_build_stays_done_when_the_spec_changes_later (only the way "done" is reached differs). Make one test with two setups. Saves about 0.2 s. |
| test_a_withdrawn_change_is_closed_not_stuck (2 cases) | A Withdrawn: line closes an intent or bug | keep | Only test of withdrawn routing. |
| test_templates_explain_withdrawing_and_came_from | The templates mention `Withdrawn:` and `Came from:` | keep | Wiring: the token code reads. 0.01 s. |
| test_a_template_comment_does_not_withdraw | The intent template's comment does not withdraw | keep | Only test that the shipped template itself is not withdrawn. |
| test_a_small_build_is_done_once_its_pr_merges | A merge commit from build/<slug> means done (#122) | keep | Bug regression (#122); real git merge with an earlier main merge. |
| test_a_squash_merged_small_build_is_done_too | A squash `(#12)` commit means done (#122) | keep | Counterpart of the merge-commit form; users squash. |
| test_other_commits_dont_count_as_the_build_merging (6 cases) | Six near-miss subjects do not count as a merge | keep | Bug regression (#122). 0.67 s; one repo, loop the six subjects, would be about 0.2 s (cheapen possible). |
| test_a_merged_small_build_stays_done_when_the_spec_changes_later | A merged small build stays done after a spec edit | merge | See the merged build test above. |
| test_a_fast_path_bug_is_done_once_its_pr_merges | A fast-path bug is done on merge (#148) | keep | Bug regression (#148). |
| test_a_squash_merged_fast_path_bug_is_done_too | The same for a squash merge | keep | Counterpart; users squash. |
| test_a_bug_report_merged_from_the_build_branch_is_not_the_fix | A bug report merged from build/<slug> is not a done fix | keep | Bug regression (#148 full path). |
| test_a_spec_without_a_bug_is_never_a_fast_path | A spec with no bug.md is not a fast path | keep | Only test of that guard. |
| test_a_tooling_intent_routes_to_the_plan_not_the_spec | Kind: tooling skips the spec (#221) | keep | Bug/feature test of #221. No git. |
| test_a_tooling_plan_routes_to_the_build | A tooling plan routes to build | keep | Only test of that step. |
| test_a_squash_merged_tooling_change_is_done (2 cases) | A tooling change squashed with chore( or ci( is done | keep | #221. The two prefixes may be one regex; unsure if both are needed, but each case is 0.04 s. |
| test_a_tooling_plan_goes_out_of_date_when_its_intent_changes | A tooling plan's base is its intent (#221) | keep | Bug/feature test of #221. |

Savings if every recommendation here is taken: ~0.6 s (basis: the two merges 0.3 s, the near-miss loop 0.45 s minus overlap, the kind line 0.1 s).

## tests/test_roadmap.py
What it covers: `check_roadmap`: docs/roadmap.md, intents and adjustment records agree (#81). Time: 0.1 s. Tests: 30 functions, 50 cases.

All but one function are pure file writes in tmp_path with no git and no subprocess, so cost is already near zero. Verdicts below are on duplication only.

| test | what it protects | verdict | why |
|---|---|---|---|
| test_no_roadmap_means_no_check | No roadmap file means no check | keep | Only test of the optional-check promise. |
| test_agreeing_roadmap_and_intents_pass | A correct roadmap passes | keep | Baseline "no false positives" test. It also covers a draft milestone with no exit criteria. |
| test_the_shipped_template_passes_with_no_changes | The shipped template passes the check | keep | Only test that the template stays valid. |
| test_bug_only_folders_are_ignored | Folders with only bug.md need no row | keep | Only test of that. |
| test_an_intent_without_a_row_fails | An intent with no roadmap row fails | keep | Only test of that failure. |
| test_a_row_without_a_change_fails | A row naming no change fails | keep | Only test of that failure. |
| test_the_intent_names_one_real_milestone (3 cases) | Missing, malformed or unknown Milestone line | keep | Each case is a different message. |
| test_a_milestone_line_in_a_comment_does_not_count | A Milestone line inside a comment is ignored | keep | Only test of comment handling. |
| test_the_row_sits_under_the_intents_milestone | The row sits under the intent's milestone | keep | Only test of that. |
| test_row_statuses_and_the_tick (3 cases) | Done tick and allowed statuses | keep | Different messages per case. |
| test_an_unbuilt_change_must_be_planned | A done row needs a merged build | keep | Only test of that. |
| test_its_build_branch_may_mark_it_done | build/<slug> may mark a row done | keep | Only test of the exemption. |
| test_a_milestone_build_branch_may_mark_it_done (2 cases) | build/<slug>-m<n> may mark it done (#395) | keep | Bug regression (#395). |
| test_build_md_pr_open_must_be_done | build.md saying PR open means the row must be done | keep | Only test of that. |
| test_an_unmerged_small_build_may_be_either | An unmerged small build may be planned or done | keep | Only test of that. |
| test_a_merged_small_build_must_be_done | A merged small build's row must be done | keep | The only test of merge detection in the roadmap check; real git (about 0.05 s). |
| test_a_withdrawn_intent_must_be_withdrawn | A withdrawn intent's row must say withdrawn | keep | Only test of that. |
| test_withdrawn_needs_a_withdrawn_line | A withdrawn row needs a Withdrawn: line | keep | Only test of that. |
| test_a_done_milestone_needs_its_tick_and_only_it | Tick only on done milestones | keep | Only test of that. |
| test_a_done_milestone_has_only_done_or_withdrawn_rows | A done milestone has only done or withdrawn rows | keep | Only test of that. |
| test_a_done_milestone_has_every_exit_criterion_ticked | A done milestone has every criterion ticked | keep | Only test of that. |
| test_a_milestone_past_draft_needs_exit_criteria (2 cases) | Agreed or in-progress needs exit criteria | keep | Only test of that. |
| test_a_draft_milestone_may_have_no_exit_criteria_yet | A draft milestone may have none | merge | test_agreeing_roadmap_and_intents_pass already writes `milestone(2, "draft", [], "")` and expects no messages. No saving (0.0 s). |
| test_other_sections_are_not_milestones | A `## Later` heading is not a milestone | keep | Only test of that. |
| test_unreadable_roadmaps_fail_and_name_the_line (7 cases) | Seven parse errors name the line | keep | Each case a different parser message. |
| test_an_adjustment_line_names_an_accepted_record | An Adjustment: line must name an accepted record | keep | Only test of that. |
| test_records_are_checked_field_by_field (9 cases) | Nine record field errors | keep | Each case a different message. |
| test_a_superseded_record_must_say_so | A superseded record must be marked superseded | keep | Only test of that. |
| test_a_badly_named_record_fails | A badly named record fails | keep | Only test of that. |
| test_make_validate_runs_the_roadmap_check | `sdlc check` runs the roadmap check | keep | Only test of the wiring in cli.py. |

Savings if every recommendation here is taken: ~0 s (basis: whole file takes 0.1 s).

## tests/test_resolve.py
What it covers: .sdlc-local overrides: resolve(), extend() block operations, override checks, git-ignored override detection. Time: 0.6 s. Tests: 23 functions, 27 cases.

| test | what it protects | verdict | why |
|---|---|---|---|
| test_without_an_override_the_framework_file_is_used | No override gives the framework file | keep | Baseline for resolve(). |
| test_a_whole_file_override_replaces_it | A whole-file override replaces it | keep | Only test of that. |
| test_a_project_can_add_a_file_the_framework_lacks | A project can add a new skill file | keep | Only test of that. |
| test_replace_swaps_a_heading_block_and_its_subsections | Replace swaps a heading block with its subsections | keep | Only test of replace. |
| test_a_subsection_is_its_own_block | A `###` heading is its own block | keep | Only test of that. |
| test_append_and_prepend_keep_the_block | Append and prepend keep the block | keep | Only test of the two operations. |
| test_append_to_a_middle_block_keeps_the_gap_before_the_next | Append to a middle block keeps the blank line | keep | Only test of that spacing. |
| test_a_bare_append_or_prepend_is_for_the_whole_file | An unnamed append or prepend is for the whole file | keep | Only test of that. |
| test_names_ignore_case_and_spacing_and_operations_apply_in_order | Names ignore case; operations apply in order | keep | Only test of that. |
| test_a_marked_block_is_a_finer_target | `<!-- block: x -->` is a target | keep | Only test of marked blocks. |
| test_headings_inside_code_fences_are_not_blocks | Fenced headings are not blocks | keep | Only test of that. |
| test_text_outside_operations_is_ignored | Text outside operations is ignored | keep | Only test of that. |
| test_a_bad_extension_says_why (3 cases) | Unknown block, no operations, nameless replace raise OverrideError | keep | Different messages. |
| test_code_and_guardrails_cant_be_overridden (3 cases) | scripts/, hooks/ and src/ cannot be overridden | keep | Guardrail: protects the rule that hooks stay unreplaced. |
| test_only_markdown_extends_block_by_block | An extends marker only works in Markdown | keep | Only test of that. |
| test_validate_reports_an_override_whose_block_is_gone | check reports a stale override and ignores local.mk and the hook table | keep | Only test of that report. |
| test_validate_accepts_the_local_hook_table_beside_the_frameworks | The local hooks.tsv is not an override (#367) | keep | Bug regression (#367). |
| test_sdlc_new_uses_the_projects_template_without_block_markers | `sdlc new` uses the override with markers stripped | keep | Only test that the override reaches `new`. |
| test_resolve_script_prints_the_effective_file | resolve.sh prints the file; exit 1 for a missing one | keep | Only test of resolve.sh, which every skill stub calls. 0.43 s for two bash and python starts; cheapen not possible without dropping the script check. |
| test_the_framework_templates_header_block_is_there_to_extend | The intent and bug templates keep their `header` block | keep | Wiring: a project override names it. |
| test_a_replacement_keeps_the_gap_before_the_next_block_and_empty_removes_it | Replace spacing and an empty replace | keep | Only test of that spacing. |
| test_an_override_git_ignores_fails_validate_naming_the_rule | A git-ignored override fails check (#254) | keep | Bug regression (#254). Needs real git. |
| test_ignored_overrides_are_skipped_outside_a_git_repo | Outside git the ignore check is skipped | keep | Only test of the no-git fallback. |

Savings if every recommendation here is taken: ~0 s (basis: file takes 0.6 s, 0.43 s of it is one script call that is the only test of resolve.sh).

## tests/test_agent_apps.py
What it covers: create-agent-apps.py: identity naming, the manifest flow server, App reuse, config files, GitHub API errors. Time: 6.4 s. Tests: 24 functions, 43 cases.

Cost note: about 5.5 s of the 6.4 s is waiting, not work. Every local server (`fake_api` fixture, `_serve`, and the server in test_browser_flow_creates_and_installs_the_app) is started with `serve_forever()` and stopped with `shutdown()`. serve_forever polls every 0.5 s by default, so each shutdown waits up to 0.5 s. That is 9 + 1 + 4 shutdowns at about 0.45 s. Passing `poll_interval=0.01` to the three `serve_forever` calls fixes it. This is the single biggest saving in the audit set.

| test | what it protects | verdict | why |
|---|---|---|---|
| test_one_app_is_named_after_the_repo_and_may_change_workflows | One App named after the repo with workflows write | keep | Only test of the permissions the App is created with. |
| test_manifest_has_no_webhook_and_comes_back_here | The manifest has no webhook and local redirect URLs (#102) | keep | Bug regression (#102). |
| test_browser_flow_creates_and_installs_the_app | Whole browser flow: start, state check, created, installed, files written | cheapen | Only test of the end-to-end flow, but pays 0.5 s for `shutdown`. poll_interval=0.01 makes it about 0.05 s. |
| test_nothing_is_created_unless_confirmed | The prompt defaults to yes and n declines | keep | Only test of the confirm gate. |
| test_there_are_no_per_persona_options | --per-persona and --groups exit with an error | cut | argparse rejects unknown flags without any test of ours; the test asserts only that a deleted option stays deleted. No caller passes these (grep of tests and scripts finds only this file). |
| test_prefix_is_made_safe_for_github (6 cases) | Prefix is made safe for GitHub names | keep | Only test of safe_prefix; pure, 0.0 s. Last case `!!!` is what ask_prefix retries on. |
| test_prefix_is_asked_first_and_defaults_to_the_repo | The prefix prompt defaults and retries | keep | Only test of ask_prefix. |
| test_repo_key_matches_the_bash_side | The Python repo key equals what agent-identity.sh reads | keep | Only test of the Python/bash contract. 0.1 s for one bash call. |
| test_existing_apps_are_found_once_through_pointers | Pointers to a shared config are de-duplicated | keep | Only test of pointer de-duplication. |
| test_reusing_an_app_links_this_repo_without_creating_anything | Reuse writes only a pointer | keep | Only test of reuse. |
| test_existing_configs_are_never_replaced_silently | Existing configs are reported as clashes | keep | Only test of clashes(). |
| test_new_config_can_live_anywhere_with_a_pointer_left_behind | A config elsewhere leaves a pointer | keep | Only test of that. |
| test_main_refuses_to_replace_without_force | main refuses to replace a config | keep | Only test of the user-facing refusal. |
| test_main_use_shares_an_app_across_repos | `--use` shares an App across repos | keep | Only test of `--use`. |
| test_conversion_failures_become_readable_errors (9 cases) | Nine GitHub answers become readable errors | cheapen | Each case starts a fresh HTTP server, which costs 0.45 s to shut down. 4.1 s -> about 0.3 s with poll_interval=0.01 (or one module-scoped server). The cases themselves are real GitHub replies (404, 422, 401, 403, 502, bad JSON). |
| test_conversion_timeout_is_readable | A timeout reads "didn't answer" | keep | Only test of that; already no server. |
| test_good_conversion | A good reply converts | cheapen | Same shutdown wait; 0.5 s -> about 0.05 s. Could also merge into test_browser_flow (which patches `convert` itself), but then `convert()` loses its only happy-path test; keep. |
| test_failed_exchange_writes_nothing_and_can_be_retried | A failed exchange writes nothing and can be retried | cheapen | Only test of retry; pays a server shutdown. 0.54 s -> about 0.1 s. |
| test_skipping_the_app_records_it_with_the_ways_to_recover | Skipping records the recovery hint | keep | Only test of /next. |
| test_start_page_explains_sign_in_and_taken_names | The start page says to sign in and what a taken name is | cheapen | Server shutdown wait again. It is a text check of a page (wording), so unsure it needs a server: could assert on the page builder directly, if one exists. 0.52 s -> about 0.05 s with poll_interval. |
| test_open_api_refuses_anything_but_https_or_a_local_test_server (5 cases) | open_api refuses file:, ftp:, gopher:, plain http off-machine | keep | Bug regression (#135, ruff S310). `API` comes from SDLC_GITHUB_API in the environment, so a bad scheme can arrive. Cases are pure. |
| test_open_api_opens_https_and_a_local_test_server (3 cases) | open_api accepts https and local http | keep | Counterpart (#135). |
| test_a_refused_api_url_reads_as_github_not_answering | A refused URL becomes "GitHub didn't answer" | keep | Only test of that mapping. |
| test_store_key_puts_the_key_in_the_keyring_with_its_label | secret-tool is called with the right argv | keep | Bug regression (#248). |

Savings if every recommendation here is taken: ~5.6 s (basis: times.json shows 4.09 s for the 9-case test, 0.5 s each for browser flow, good conversion, start page and failed exchange; each minus about 0.05 s of real work).

## tests/test_change_file.py
What it covers: change.toml parse, validate, sweep and sync-changes, how routing treats it, and the CI check that a build PR must mark it done (#272). Time: 4.4 s. Tests: 19 functions, 41 cases.

| test | what it protects | verdict | why |
|---|---|---|---|
| test_render_round_trips_quotes_and_unicode | render then parse gives the same meta | keep | Only test of the round trip. |
| test_unreadable_files_are_refused (6 cases) | Six malformed files raise MetaError | keep | A person edits this file by hand; each case is a different message. |
| test_validate_holds_the_file_to_its_folder (5 cases) | check_meta compares file, folder and heading | keep | Bug regression (#272 part 2). |
| test_validate_reports_it | `sdlc check` reports a mismatch | cheapen | Only test of the wiring, but it builds a git repo (`init_repo`, `commit`) when only files are needed (the test_roadmap file does the same wiring test with tmp_path). Saves about 0.1 s. |
| test_sweep_fills_in_a_repo_with_no_files | sync-changes writes missing files with --fix | keep | Only test of the first-time fill. 0.23 s; git needed for the merge. |
| test_sweep_marks_a_missed_merge_done | A merged build with an open file is marked done | keep | Only test of that case. |
| test_sweep_leaves_a_reverted_build_open | A reverted build is left open and reported | keep | Only test of revert handling. |
| test_sweep_never_turns_done_back_to_open | done is never reverted to open | keep | Only test of that safety. |
| test_a_build_branch_marked_done_is_not_done_until_it_merges | done on a build branch is not done until merged | keep | Only test of that routing detail. |
| test_a_mislaid_file_doesnt_bring_its_status | A file that names another change is not trusted | keep | Only test of that. |
| test_withdrawing | A Withdrawn: line sets status withdrawn | keep | Only test of that sweep path. |
| test_an_unreadable_file_is_left_for_a_person | An unreadable file is reported, not rewritten | keep | Only test of that. |
| test_a_shallow_clone_doesnt_guess | A shallow clone cannot tell if a merge happened | keep | Only test of the shallow guard (CI uses shallow clones). |
| test_bad_arguments (3 cases) | sync-changes argument errors exit 2 | cheapen | Argument checks run before git; the `commit(repo...)` fixture is not needed. Saves about 0.1 s. |
| test_open_leaves_out_done_and_withdrawn | `next --open` hides done and withdrawn | keep | Only test of the flag. |
| test_status_shows_it | `status` prints done with the PR | keep | Only test of that output. |
| test_ci_holds_a_build_pr_to_done (12 cases) | check-plan-first.sh holds a build PR to status done | cheapen | Rule's holder (intent.one-stage, build.plan-approved) through check-plan-first.sh, and the only test of the CI check. Each case is bash plus two python starts (about 0.27 s). The planned/fast-path cross product doubles the cost: the status check does not depend on the kind. Keep the 6 branch/text cases with bug=False and keep one bug=True case. About 2.7 s -> 1.5 s. |
| test_the_roadmap_row_and_the_status_agree | A done roadmap row needs change.toml done | keep | Only test of that roadmap rule. |
| test_withdrawal_reads_the_line_in_either_file_then_change_toml | withdrawal() reads intent.md or bug.md, then change.toml (#286) | keep | Bug regression (#286). |

Savings if every recommendation here is taken: ~1.4 s (basis: times.json 2.7 s for the 12 cases, 5 dropped at about 0.27 s each, plus 0.1 s each from two repo-less setups).

## tests/test_check_after_review.py
What it covers: the SDLC_CHECK_AFTER_REVIEW gate script against a fake gh, and the workflows' `if` and `name` conditions evaluated in Python (#163). Time: 1.3 s. Tests: 28 functions, 63 cases.

Cost note: the gate tests run bash plus jq with a fake `gh` script, about 0.1 s each; the workflow tests read YAML with a hand-written parser and are near free. No repo-level setup is wasted. `load()` is a small YAML reader written for these files; it is test code only used here and in test_workflow_names (which has its own `load`).

| test | what it protects | verdict | why |
|---|---|---|---|
| test_a_clean_review_runs_check | A clean review runs make check and claims the head (#237) | keep | Only test of the happy path of the gate, and bug regression (#237). |
| test_the_review_posting_with_the_job_token_counts_but_its_ci_change_thread_does_not | github-actions threads count, the CI-change thread does not (ADR 0001) | keep | Only test of that distinction. |
| test_an_open_important_thread_waits_and_says_why | An open Important thread waits with a clear message | keep | Only test of the message and its 140-character limit. |
| test_a_review_that_isnt_green_waits (3 cases) | No review, running review, or failed review waits | keep | Each case is a different message. |
| test_a_green_review_alone_isnt_clean | A green review with an open thread still waits (#130) | keep | Bug regression (#130). |
| test_the_newest_status_of_each_context_counts | Only the newest status per context counts | keep | Only test of that rule. |
| test_check_runs_once_per_head (3 cases) | A head that already has a check status is skipped | keep | Only test of run-once-per-head. |
| test_a_cancelled_check_can_run_again | A cancelled check can run again | keep | Only test of that. |
| test_a_head_claimed_by_a_live_run_is_left_to_it (3 cases) | A head claimed by a queued or running workflow is skipped (#237) | keep | Bug regression (#237). |
| test_a_claim_left_by_a_finished_run_doesnt_hold_the_head | A claim from a finished run does not hold the head | keep | Only test of the stale-claim release (#237). |
| test_the_check_label_runs_it_even_when_the_head_is_claimed | --force runs a claimed head | keep | Only test of --force over a claim. |
| test_it_fails_when_the_claiming_run_cant_be_read | An unreadable claiming run fails loudly (exit 3) | keep | Only test of fail-closed behaviour on that path. |
| test_a_stale_head_or_closed_pr_does_nothing | A newer push or a closed PR skips | keep | Only test of those. |
| test_the_check_label_runs_it_whatever_the_review_says | The check label bypasses the review but not a stale head | keep | Only test of --force semantics. |
| test_it_fails_when_github_cant_be_read_or_written (4 cases) | Each failed API call exits 3 | keep | CI behaviour users hit (502s); fail-closed. |
| test_it_refuses_bad_arguments (5 cases) | Bad usage exits 2 | keep | Only test of usage errors; also what test_scenario's consumer check relies on. Pure bash, cheap. |
| test_ci_check_hands_same_repo_prs_over_only_when_on (5 cases) | The `check` job is deferred only for same-repo PRs when the setting is on | keep | Only test of the DEFERRED condition. |
| test_a_deferred_ci_check_runs_nothing_and_never_carries_the_required_name | A deferred job never takes the required `check` name (#206, #236) | keep | Bug regression (#206, #236). |
| test_the_gate_runs_on_same_repo_prs_only_and_only_when_on (19 cases) | The gate job's `if` for 19 events | keep | Only test of the gate's trigger table, including #223 and #219. Pure Python. |
| test_a_new_head_cancels_the_old_heads_check_and_nothing_else_does | The concurrency groups cancel only an older head | keep | Only test of the concurrency rule. |
| test_pr_code_runs_with_no_github_token | PR code runs without a GitHub token | keep | Security guard on the workflow; no other test reads the make-check job this way. |
| test_check_tests_the_merge_of_the_gated_head_and_posts_the_status | make-check tests the merge of the gated head and posts a status | keep | Only test of that workflow wiring (#244). Wording-style asserts, but each is a token a script reads. |
| test_the_gate_feeds_the_script_and_the_label_forces_it | The workflow passes PR, head and --force to the script; workflow names match `workflow_run` | keep | Only test of that wiring (#223). |
| test_the_gate_runs_on_sdlc_runner_and_make_check_on_the_heavy_one | gate on the light runner, make-check on the heavy one (#222) | cut | tests/scripts/test_agent_identity.py::test_every_job_runs_on_sdlc_runner_with_the_fork_guard runs per workflow file (all of .github/workflows/*.yml, HEAVY_JOBS map) and fails on any wrong runs-on. Same constants (RUNS_ON, RUNS_ON_HEAVY). Check that HEAVY_JOBS lists make-check for this workflow first. Saves under 0.05 s. |
| test_the_setting_is_listed_and_documented | The setting is in sync-sdlc.sh and settings.md | unsure | The sync-listing half is covered by test_agent_identity.py::test_every_variable_the_synced_workflows_read_is_listed_by_the_sync. The settings.md wording half has no generic test (test_plan_amends, test_main_docs_only, test_local_check each check their own row). A single "every synced variable has a settings.md row" test would replace five of these and settle it. |
| test_the_gate_script_is_executable_in_git | check-gate.sh is mode 100755 in git | cut | Duplicate: test_scenario.py asserts all `*.sh` in the synced consumer are 100755 (line 119), and checks check-gate.sh by name (line 2131). The in-repo mode is also what the consumer test copies. Saves 0.01 s. |
| test_the_jobs_names_say_the_result_is_the_check_status | gate and make-check names end with "the result is the check status" (#219) | keep | Bug regression (#219). |
| test_the_make_check_job_keeps_sdlc_mks_inputs_out_of_makes_environment | The job's PR env does not reach `make` (#313) | keep | Bug regression (#313); named in CLAUDE.md "Known mistakes". |

Savings if every recommendation here is taken: ~0 s (basis: whole file takes 1.3 s and its cuts are workflow-text reads of a few milliseconds each).

## Tally

| file | keep | merge | cheapen | cut | unsure | rows |
|---|---|---|---|---|---|---|
| tests/test_hooks.py | 22 | 8 | 4 | 2 | 1 | 37 |
| tests/test_routing.py | 34 | 3 | 0 | 0 | 0 | 37 |
| tests/test_roadmap.py | 29 | 1 | 0 | 0 | 0 | 30 |
| tests/test_resolve.py | 23 | 0 | 0 | 0 | 0 | 23 |
| tests/test_agent_apps.py | 18 | 0 | 5 | 1 | 0 | 24 |
| tests/test_change_file.py | 16 | 0 | 3 | 0 | 0 | 19 |
| tests/test_check_after_review.py | 25 | 0 | 0 | 2 | 1 | 28 |

# Audit C: request_review, descopes, work_on, pr_title, auto_merge, auto_merge_rule, agent_identity

Rules holders: none of these seven files holds a `test:` entry in `.sdlc/docs/rules.md`. `findings.request-review` is listed as held by "nothing", but `test_skills_ask_for_a_review_through_request_review` is its de facto guard, so it is kept.
Nothing here tests an impossible input at length. The cost is almost all in one place: real sleeps in test_request_review.py.

## tests/scripts/test_request_review.py
What it covers: request-review.sh (when it adds the `review` label, how it waits for the PR head and for a review run), plus three unrelated tests that live here (gitignore baseline, v0.9.1 notes). Time: 48.0 s. Tests: 27 functions, 46 cases.

Where the time goes (times.json): 45 s of the 48 s is `sleep`. The fixture `request_review` in tests/scripts/conftest.py sets REQUEST_REVIEW_WAIT=2 and REQUEST_REVIEW_POLL=1, so every "nothing showed up" path waits 2 s (the script's `until_ok` loop). Per test: stale label again 12.8 s (6 cases), no review started 8.65 s (4), finds target run 6.62 s, falls back 4.46 s (2), waits for head before stale label 4.2 s, plus four tests at about 2.1 s each. Fix: make the fixture default `wait=0` (one check, no sleep) and add a `wait` argument to `go()`. Only `test_request_review_waits_for_github_to_show_the_push` needs `WAIT=2 POLL=1` (it counts 3 polls). No script change needed (POLL must stay an integer, as `waited` is bash integer arithmetic).

| test | what it protects | verdict | why |
|---|---|---|---|
| test_request_review_adds_the_label_when_auto_merge_is_off | label added when auto-merge is off | keep | only test of the plain label path that CI/sessions hit; 0.17 s |
| test_request_review_leaves_the_push_review_alone_when_auto_merge_is_on | spellbound3d PR #95: label cancelled the push's review | keep | bug regression (#95 in comment). Could also absorb test_request_review_counts_a_finished_review_of_the_push |
| test_request_review_adds_the_label_when_no_review_started_on_the_push (4 cases) | label added when no run, skipped, cancelled, other workflow | cheapen | 8.65 s, all of it the 2 s wait per case. With `wait=0` about 0.5 s |
| test_request_review_finds_a_pull_request_target_review_by_its_name | ADR 0001: pull_request_target runs are found by display title | cheapen | 6.62 s: three "no match" cases each wait 2 s. With `wait=0` about 0.3 s |
| test_request_review_counts_a_finished_review_of_the_push | a finished run on the push counts | merge | same call as test_request_review_leaves_the_push_review_alone_when_auto_merge_is_on with conclusion "success"; make it a second case there |
| test_request_review_again_labels_once_the_last_review_has_finished (6 cases) | #287 / spellbound3d PR #316: `--again` after a finished review | keep | bug regression (#287). 0.6 s, no sleeps (head matches at once) |
| test_request_review_again_still_checks_the_sha | `--again` still rejects missing or bad sha | merge | same exits as test_request_review_usage (no args, bad sha); fold into it |
| test_request_review_again_leaves_a_running_review_alone (3 cases) | `--again` never cancels a queued/running review | keep | only test of that path (#287 behaviour); 0.15 s |
| test_request_review_again_still_waits_for_the_prs_head | `--again` waits for the pushed head | cheapen | 2.15 s of waiting; with `wait=0` the old head is reported at once (what is asserted). About 0.1 s |
| test_request_review_falls_back_to_the_runs_when_the_variable_cant_be_read (2 cases) | 403/500 on SDLC_AUTO_MERGE falls back to runs | cheapen | 4.46 s: the no-run half waits 2 s per case. With `wait=0` about 0.3 s |
| test_request_review_reads_an_unset_variable_as_off | 404 means unset, not unreadable | keep | only test of the 404 branch |
| test_request_review_waits_for_github_to_show_the_push | polls until the head matches (3 polls) | keep | only test of the polling itself; needs real `WAIT=2 POLL=1`, about 2.1 s. Keep this one as the single sleeper |
| test_request_review_never_labels_the_old_head | never labels while the head is old | cheapen | 2.13 s waiting; `wait=0` gives the same output |
| test_request_review_leaves_a_label_that_is_already_on (4 cases) | label already on and run queued/running is left alone | keep | only test of that path; 0.4 s, no sleeps (run found at once) |
| test_request_review_adds_a_stale_label_again (6 cases) | #371 on #370: cancelled run leaves label on, nothing reviews | cheapen | bug regression, keep the test; 12.8 s is the 2 s wait per case (looking for an unfinished run that is not there). With `wait=0` about 0.8 s |
| test_request_review_waits_for_the_head_before_taking_a_stale_label_off | no DELETE while head is old | cheapen | 4.2 s: two waits (run look-up, then head). With `wait=0` about 0.1 s |
| test_request_review_says_when_it_couldnt_take_a_stale_label_off | message when DELETE fails | cheapen | 2.15 s waiting for an unfinished run; `wait=0` same result |
| test_request_review_from_another_checkout_names_the_prs_head | spellbound3d#183: named the checkout's sha, not the PR's | keep | bug regression (spellbound3d#183). Uses a tiny git init (0.27 s); needed, it tests git rev-parse in the script |
| test_request_review_on_the_prs_branch_names_the_local_push | skills' case: just pushed, GitHub shows old head (#105) | keep | bug regression (#105). Could absorb the next test |
| test_request_review_says_when_it_couldnt_add_the_label | message when label POST fails | keep | only test of that branch; 0.1 s |
| test_request_review_usage | exit 2 on no args or bad sha | keep | only test of usage; absorbs the `--again` sha test |
| test_request_review_rejects_a_bad_sha_even_when_it_cant_tell_the_repo | bad sha reported before repo lookup | keep | bug regression (comment: "used to come first and exit 0") |
| test_skills_ask_for_a_review_through_request_review | the three skills name the script, never add the label | keep | de facto holder of rule `findings.request-review` (rules.md says "nothing"); wiring check allowed by CLAUDE.md |
| test_request_review_expands_the_checkouts_head_for_the_runs_api | short or missing sha expanded to full for the runs API | merge | same setup and assertion as test_request_review_on_the_prs_branch_names_the_local_push (None sha); add the short-sha case there and drop one git init (0.24 s) |
| test_baseline_gitignore_keeps_the_build_skill_while_ignoring_build_output | #103: bare `build/` ignored the build skill | keep | bug regression (#103). Misplaced: belongs in tests/scripts/test_gitignore_baseline.py. Uses git init, needed for `git check-ignore` |
| test_the_build_skill_stays_tracked_under_a_projects_own_build_rule | skill folder is not matched by a project `build/` rule | merge | same repo setup and check-ignore as the test above; can be one test with two repos' worth of files (saves a git init, about 0.1 s) |
| test_v0_9_1_upgrade_steps_name_commands_that_exist | the v0.9.1 release notes name commands that exist | unsure | a frozen, already shipped notes file checked against current script text; no issue cited. Settle: do consumers on old versions replay old upgrade steps (the `## Upgrade steps` section /sdlc carries out)? If yes keep (0 s anyway); if notes are never replayed, cut |

Savings if every recommendation here is taken: ~43 s (basis: times.json sum of the sleeping tests, about 45.2 s, minus the 2.1 s that test_request_review_waits_for_github_to_show_the_push must keep, plus about 0.3 s from the merges).

## tests/scripts/test_descopes.py
What it covers: descopes-decided.sh and descopes-status.sh against a fake gh (who may approve a descope, session-decision or CI-change thread, how a resolve or review settles it), plus text checks that the workflow and prompts use the markers the scripts read. Time: 4.1 s. Tests: 37 functions, 55 cases.

| test | what it protects | verdict | why |
|---|---|---|---|
| test_descopes_with_none_pass | no descope threads: passes | keep | only test of the empty case CI hits on most PRs |
| test_a_descope_waits_for_a_persons_reply | a descope with no or only an App reply blocks | keep | only test of the core gate; also absorbs the long-text test below |
| test_an_approved_reply_from_a_person_decides_it_and_names_them | person's Approved reply settles it | keep | only test of the approval path |
| test_a_descope_sent_back_waits_for_a_review_after_the_reply | send-back needs a re-review | keep | only test of that path |
| test_a_thread_left_open_needs_the_approved_reply | #275: an agent reply from the person's account is no decision | keep | bug regression (#275) |
| test_resolving_without_a_reply_or_before_a_review_doesnt_settle_it | resolve alone or before review does not settle | keep | only test of those two states |
| test_every_descope_must_be_decided | one open among several blocks; others' threads ignored | keep | only test of the multi-thread rule |
| test_descopes_fail_closed_when_unreadable | exit 3 when threads cannot be read | keep | only test of fail-closed |
| test_descope_reasons_fit_a_status | reason stays within 140 chars | merge | the same length check is in test_a_thread_left_open_needs_the_approved_reply and test_a_ci_change_waits_for_a_persons_approved_reply; add a long first comment to test_a_descope_waits_for_a_persons_reply |
| test_descopes_status_moves_only_between_posted_and_a_descope (7 cases) | descopes-status.sh sets or clears claude-review only when it owns the state | keep | only test of descopes-status.sh transitions |
| test_descopes_status_says_who_approved_when_it_clears | status text names the approver | merge | with test_descopes_status_clears_a_session_decision_once_approved and test_descopes_status_clears_a_ci_change_once_approved: one parametrized "status clears once approved" over descope/session/CI threads |
| test_descopes_status_fails_when_it_cannot_check | status script exits 1 when unreadable | keep | only test of that branch |
| test_the_review_and_each_reply_check_the_descopes | workflow wiring: review calls the check, descopes workflow triggers | keep | only test of that wiring (text check, wiring only per CLAUDE.md) |
| test_the_descopes_check_runs_mains_scripts_not_the_prs | #310: PR cannot swap the script that sets claude-review | keep | bug regression (#310), security wiring |
| test_the_review_rules_and_skill_use_the_lead_in_the_script_reads | prompts write the `Descope: needs approval` token the script reads | merge | same kind of check as the next two; one "tokens the script reads appear in the prompts" test |
| test_the_review_rules_write_the_checked_list_the_script_reads | #365: `descopes-checked:` marker in REVIEW.md | merge | into the same token test; keeps #365 |
| test_one_reply_approves_a_session_decisions_thread | session-decision thread approved by a person | keep | only test of that thread kind |
| test_a_session_decisions_thread_waits_for_a_person_not_the_app | App reply does not approve a session decision | keep | only test of that |
| test_a_session_decisions_thread_sent_back_waits_for_a_re_review | session decision sent back | keep | only test of that |
| test_an_older_plan_changes_thread_still_counts | old "Plan changes" lead-in still read | keep | back-compat for threads already open on PRs |
| test_the_session_decisions_lead_in_is_written_where_the_script_reads_it | prompts and skills write the session-decisions token | merge | into the token test above |
| test_descopes_status_clears_a_session_decision_once_approved | status clears for session decision | merge | see status test above |
| test_a_ci_change_waits_for_a_persons_approved_reply | CI-change thread needs a person's Approved (ADR 0001, #293) | keep | bug/ADR regression (#293) |
| test_a_ci_change_isnt_settled_by_a_reply_resolve_and_re_review | CI change has nothing to build, only Approved settles | keep | ADR 0001 rule, only test |
| test_only_the_review_job_posts_a_ci_change_thread | CI thread read only from github-actions | keep | only test of the author check |
| test_a_descope_from_either_reviewer_login_is_read | ADR 0001: both reviewer logins read | keep | only test of the claude/github-actions login switch |
| test_descopes_status_clears_a_ci_change_once_approved | status clears for CI change | merge | see status test above |
| test_a_reply_and_an_approving_review_of_the_head_settle_a_ci_change | #318: approving review plus reply settles | keep | bug/feature regression (#318) |
| test_a_ci_change_needs_both_from_one_person_on_the_head (10 cases) | #318: each missing piece blocks | keep | #318; 0.69 s, each case is a different gate input a person can produce |
| test_unreadable_reviews_fail_closed | unreadable reviews exit 3 | keep | only test of that |
| test_reviews_are_read_only_for_an_unapproved_ci_change | reviews API not called when not needed | keep | #318 behaviour, only test of the lazy read |
| test_a_finding_that_quotes_a_marker_is_not_that_thread (4 cases) | #334: a finding quoting a marker is no thread | keep | bug regression (#334) |
| test_a_descope_a_person_resolved_is_settled_once_a_review_ran_after_its_last_comment | #365/#391: a person's resolve plus a re-review settles | keep | bug regression (#365, #391) |
| test_a_later_review_that_doesnt_list_a_resolved_descope_doesnt_settle_it (3 cases) | PR #392: review must list the thread in descopes-checked | keep | bug regression (PR #392) |
| test_a_descope_a_person_resolved_before_any_re_review_waits_for_one | resolve before review waits | keep | #365 behaviour, only test |
| test_a_descope_the_agents_app_resolved_is_not_settled | App's resolve never settles | keep | only test of that |
| test_a_persons_resolve_doesnt_settle_session_decisions | resolve does not settle session decisions | keep | only test of that |

Savings if every recommendation here is taken: ~0.3 s (basis: each fake-gh script run costs about 0.07 s; the merges remove about 4 runs). Not worth chasing for time; the merges are for tidiness.

## tests/scripts/test_work_on.py
What it covers: work-on.sh (#279): makes a change's own worktree on the right branch, moves it between stages, opens Claude or a terminal window. Time: 15.1 s. Tests: 32 functions, 49 cases.

Cost note: the `world` fixture builds a seed repo, a bare clone and a second clone for every test (several git subprocesses, 0.2-0.4 s per test) before work-on.sh runs its own git. Cheaper: build the seed and `origin.git` once per module and `shutil.copytree` them per test; tests that add branches add them on a copy. Expected saving about 2-3 s of the 15 s. Usage-error tests do not need a clone if run with `cwd=tmp_path` (check that the script reads usage first).

| test | what it protects | verdict | why |
|---|---|---|---|
| test_a_number_takes_the_changes_one_unmerged_branch | number alone picks the one open branch, prints the start command | keep | only test of the base path |
| test_with_no_branch_it_takes_the_stage_make_next_gives (3 cases) | stage taken from `make next` (plan, tooling, build) | keep | only test of branch choice |
| test_it_stops_when_the_branch_isnt_clear_and_makes_nothing (6 cases) | bug/spec/done/withdrawn/unknown/two branches stop without a copy | keep | each case is a refusal a user hits; 0.75 s |
| test_bad_usage_exits_2_and_makes_nothing (7 cases) | bad arguments exit 2 and make nothing | cheapen | 1.04 s; do not clone for these (use tmp_path as cwd), and take the two cases below into this list |
| test_the_same_command_again_reopens_the_copy | rerun reopens the same copy | keep | only test of idempotence |
| test_it_never_opens_a_copy_a_claude_session_is_running_in | refuses when a claude process is in the copy | keep | only test of the /proc path; 0.91 s of which 0.2 s is a sleep that could poll for the process |
| test_a_finished_stage_moves_the_copy_on_to_the_next | merged PR moves copy plan to build | merge | near-duplicate of test_a_squash_merged_stage_moves_the_copy_on_to_the_next (only difference: a commit on the copy); parametrize both as one test |
| test_an_unfinished_stage_keeps_the_copy_where_it_is_and_still_opens_it (3 cases) | #400: copy that cannot move still opens, says why | keep | bug regression (#400) |
| test_a_copy_that_cant_move_opens_in_a_terminal_with_the_reason_first | #400 in a terminal: reason precedes the prompt | keep | #400, only test of the terminal path |
| test_in_a_terminal_claude_starts_in_the_copy_without_the_callers_identity | Claude starts with the change env, no caller token | keep | only test of identity scrubbing and prompt quoting |
| test_without_a_prompt_claude_starts_with_no_first_message | no first message when no prompt | keep | only test of that |
| test_a_prompt_on_stdin_with_no_terminal_is_printed_with_the_command | `--prompt-file -` read from stdin | keep | only test of stdin prompts |
| test_it_is_synced_and_executable | work-on.sh is committed 100755 | keep | CLAUDE.md "known mistakes" (non-executable script fails silently); one git call |
| test_without_proc_it_asks_lsof_which_folders_claude_runs_in (2 cases) | macOS: lsof fallback | keep | only test of the lsof path (macOS users hit it) |
| test_without_proc_or_lsof_it_refuses_rather_than_guess | refuses when it cannot tell | keep | only test of that |
| test_it_keeps_to_bash_3_2_which_stock_macos_has | script avoids bash 4 features | keep | only guard for macOS bash 3.2; text check, no setup |
| test_new_window_runs_work_on_again_in_a_window_titled_for_the_change | #389: window runs work-on again, title one arg, prompt deleted | keep | #389, only test of the window path |
| test_claude_in_a_new_window_keeps_the_windows_title | #393: window title kept | keep | bug regression (#393); uses script(1) |
| test_claude_in_the_persons_own_terminal_may_set_its_title | title only pinned for windows | keep | the other half of #393; 0.23 s |
| test_new_window_returns_while_the_window_stays_open | #393: output pipe not held while window runs | keep | bug regression (#393) |
| test_with_a_terminal_setting_a_number_alone_opens_a_window | #398: number alone opens a window when SDLC_TERMINAL set | keep | #398 |
| test_a_window_for_a_copy_that_cant_move_tells_its_session_why | #400 in a window | keep | #400, only test of this path |
| test_here_starts_claude_in_this_terminal_even_with_a_terminal_setting | `--here` overrides SDLC_TERMINAL | keep | only test of `--here` |
| test_without_a_terminal_setting_claude_starts_in_this_terminal | with no setting, Claude starts in the terminal | cut | duplicate of test_without_a_prompt_claude_starts_with_no_first_message (same setup, same `work_on_in_a_terminal("0063")`, same ARG 0063 garden assertion); also covered by test_in_a_terminal_claude_starts_in_the_copy_without_the_callers_identity. Saves 0.44 s |
| test_here_and_another_place_together_are_bad_usage (2 cases) | `--here` with `--new-window` or `--no-start` exits 2 | merge | into test_bad_usage_exits_2_and_makes_nothing as two more cases |
| test_new_window_without_a_terminal_setting_says_how_and_prints_the_command | no SDLC_TERMINAL: message plus command | keep | only test of that message |
| test_new_window_and_no_start_together_are_bad_usage | `--new-window` and `--no-start` exits 2 | merge | into test_bad_usage_exits_2_and_makes_nothing |
| test_new_window_with_a_terminal_that_isnt_a_command_stops_and_leaves_no_prompt | bad terminal command: stop, no leaked prompt file | keep | only test; prompt file leakage is a privacy risk |
| test_a_window_launch_that_fails_deletes_the_prompt | failed launch deletes the prompt | keep | only test of that; has a poll loop up to 10 s but ends fast |
| test_a_number_skips_a_stage_whose_pr_was_squash_merged | #388: squash-merged PR counts | keep | bug regression (#388) |
| test_a_squash_merged_stage_moves_the_copy_on_to_the_next | #388: copy moves on after squash merge | merge | with test_a_finished_stage_moves_the_copy_on_to_the_next (see there) |
| test_commits_after_the_merged_prs_head_still_keep_the_copy_where_it_is | commits after merged PR head keep the copy | keep | #388/#400 edge a user hits (extra commits) |

Savings if every recommendation here is taken: ~3 s (basis: template-copy of the origin repos in the `world` fixture about 2-3 s over 32 tests of 0.2-1.0 s, plus the cut test 0.44 s and two merged usage tests about 0.5 s).

## tests/scripts/test_pr_title.py
What it covers: check-pr-title.sh (title type vs gate artifacts), and, though the file name says otherwise, review-posted.sh and review-findings.sh against a fake gh, review-workflow wiring, and three checks of docs (REVIEW.md pass numbering, roadmap files, two release-notes files). Time: 2.0 s. Tests: 25 functions, 49 cases.

| test | what it protects | verdict | why |
|---|---|---|---|
| test_pr_title_type_matches_the_gate_artifacts_it_changes (11 cases) | #46: title type must name the gate artifact it changes | keep | bug regression (#46); 0.39 s, each case a real title |
| test_pr_title_error_names_the_types_to_use | error says "use plan or spec" | keep | only test of that message |
| test_project_review_rules_live_outside_review_md | spellbound3d clash: project rules in a separate file, six passes in order | keep | bug regression (spellbound3d added a pass, clashed with every update) |
| test_the_roadmap_is_the_projects_and_its_format_is_synced | #81: roadmap format synced, project's roadmap not | keep | #81 regression |
| test_next_and_the_upgrade_steps_know_the_roadmap | #81: next skill reads roadmap; v0.10.0 upgrade steps cover cases | unsure | the v0.10.0 half pins frozen release notes (see v0.9.1 note in test_request_review.py); the skill half is fine. Settle: whether old notes are replayed |
| test_review_posted_finds_a_summary_posted_or_edited_during_the_job | review-posted.sh finds a new summary | keep | only test of the success path |
| test_review_posted_finds_a_summary_from_either_reviewer_login | ADR 0001 two logins | keep | only test |
| test_review_posted_fails_with_no_new_summary_from_the_reviewer (5 cases) | PR #129: green action with no summary fails | keep | bug regression (PR #129) |
| test_review_posted_reads_another_reviewer_login | REVIEW_BOT override | keep | only test of the override |
| test_review_posted_fails_when_it_cannot_read_or_is_misused | exit 3 and exit 2 | keep | only test |
| test_the_gate_needs_the_summary_not_just_a_green_action | workflow wiring for the summary gate | keep | wiring check CLAUDE.md allows; only test |
| test_review_findings_fails_spellbound3d_124 | #130: three findings, no threads | keep | bug regression (#130) |
| test_review_findings_passes_when_each_finding_has_an_open_thread | count matches open Important threads | keep | only test of the pass path |
| test_review_findings_counts_the_job_tokens_findings_not_its_ci_change_thread | ADR 0001: CI thread is not a finding | keep | ADR 0001 regression |
| test_review_findings_fails_263_whose_nits_were_lost | #266: nits counted, none written | keep | bug regression (#266) |
| test_review_findings_needs_every_counted_nit_written_down (9 cases) | which text counts as a written nit | keep | #266; 0.45 s; each case is a summary shape the reviewer produces |
| test_review_findings_reads_nits_from_the_newest_summary_only | only the newest summary's nits | keep | only test |
| test_review_findings_takes_a_count_line_without_nits | old count line with no `nit=` | merge | with test_review_findings_passes_a_clean_review: one test with two summaries, each a one-line pass |
| test_review_findings_passes_a_clean_review | important=0 passes | merge | see above |
| test_review_findings_fails_when_the_count_and_threads_differ (3 cases) | count vs thread mismatch | keep | only test of the mismatch (0.22 s) |
| test_review_findings_reads_the_latest_summary_from_the_reviewer | ignores other logins and old summaries | keep | only test |
| test_review_findings_fails_when_it_cannot_read | exit 3 when unreadable | keep | only test |
| test_the_gate_checks_what_the_review_found | workflow order and wiring | keep | wiring check; only test |
| test_v0_11_0_upgrade_steps_match_what_the_sync_prints | v0.11.0 notes quote messages sync prints | unsure | frozen shipped notes against current script text, no issue cited. Settle: whether old notes are replayed; also breaks if the sync wording changes |
| test_review_findings_counts_a_finding_that_quotes_the_ci_marker | #334: finding quoting the CI marker still counts | keep | bug regression (#334) |

Savings if every recommendation here is taken: ~0.1 s (basis: merging two fake-gh runs of about 0.05 s). Nothing worth cutting for time; the file name is misleading (move the review-posted and review-findings tests to their own files).

## tests/scripts/test_auto_merge.py
What it covers: auto-merge.sh (when it enables auto-merge: variable reading, protection and ruleset checks, SDLC_AUTO_MERGE_PRS, existing method), plus a few bootstrap-github.sh `--print-protection` checks. Time: 2.5 s. Tests: 24 functions, 37 cases.

| test | what it protects | verdict | why |
|---|---|---|---|
| test_auto_merge_is_off_unless_the_repo_opts_in | unset or empty variable does nothing, quietly | keep | only test of the default |
| test_auto_merge_enables_with_the_chosen_method | merge method enabled | keep | only test of the success path |
| test_auto_merge_reads_the_repo_variable_in_a_session | session reads variable from the repo | keep | only test of the API read |
| test_auto_merge_reads_an_organization_variable | org variable counts | keep | only test |
| test_auto_merge_warns_when_it_cant_read_the_variable | spellbound3d: 403 is not "not opted in" | keep | bug regression (spellbound3d App without Variables: read) |
| test_auto_merge_is_silent_on_a_personal_accounts_repo | spellbound3d: 404/422 bodies read as the value | keep | bug regression (spellbound3d) |
| test_auto_merge_prints_a_setting_for_bootstrap | `--setting` for bootstrap, bad name exit 2 | keep | only test of `--setting` |
| test_bootstrap_reads_the_variables_like_auto_merge_does | bootstrap uses the script, not `gh variable get` | keep | bug regression (spellbound3d: gh < 2.48); text check, no setup |
| test_auto_merge_skips_and_warns_unless_an_approval_gates_the_merge (6 cases) | each missing safeguard skips and warns | keep | only test of each skip reason (0.4 s) |
| test_auto_merge_rejects_an_unknown_method | bad SDLC_AUTO_MERGE value warns | keep | only test of that message |
| test_auto_merge_reads_rulesets_too | rulesets-only repos qualify | keep | only test |
| test_auto_merge_only_warns_when_github_refuses | GitHub refusal never merges directly | keep | only test of the refusal path |
| test_spec_pr_open_offers_each_new_pr_to_auto_merge | spec PRs go through auto-merge | keep | only test of that wiring (needs `spec_repo` git setup; 0.1 s) |
| test_bootstrap_requires_the_review_status_in_every_mode | #46: claude-review required in every mode | keep | bug regression (#46); runs bootstrap three times at about 0.02 s each |
| test_bootstrap_requires_resolved_conversations_and_compares_every_setting | #91/#92 | keep | bug regression (#91, #92) |
| test_bootstrap_keeps_protection_added_by_hand | #101 finding 2: hand-added checks kept | keep | bug regression (#101) |
| test_bootstrap_and_sync_never_write_the_auto_merge_setting | scripts never set the variable | keep | only guard of the project's choice; text check |
| test_auto_merge_covers_every_pr_by_default (4 cases) | #384: None, empty, `all`, `ALL` all mean every PR | keep | #384; None and "" are different inputs (unset vs CI-empty); 0.43 s |
| test_auto_merge_agent_covers_only_the_agents_and_the_pipelines_prs (5 cases) | #384: `agent` setting covers the App and github-actions only | keep | #384 |
| test_auto_merge_agent_without_an_app_covers_only_the_pipeline | #384: no App slug | keep | #384 |
| test_auto_merge_none_or_an_unknown_value_enables_nothing (2 cases) | #384 none/unknown | keep | #384 |
| test_auto_merge_reads_the_prs_setting_from_the_repo_in_a_session | #384 reads the variable | keep | #384 |
| test_auto_merge_reports_the_method_github_kept_on_an_existing_request | #386: reports, never switches | keep | bug regression (#386) |
| test_auto_merge_reports_success_when_the_existing_request_has_the_same_method | #386 same method | keep | #386 |

Savings if every recommendation here is taken: 0 s (basis: every case is a 0.02-0.1 s fake-gh run; nothing is duplicated).

## tests/scripts/test_auto_merge_rule.py
What it covers: the one rule for SDLC_AUTO_MERGE across auto-merge.sh, request-review.sh, the workflow and bootstrap, plus rulesets, the CI approval list and the claude-review status step. Time: 2.8 s. Tests: 14 functions, 20 cases.

| test | what it protects | verdict | why |
|---|---|---|---|
| test_every_reader_of_sdlc_auto_merge_follows_the_same_rule (6 cases) | #101: auto-merge.sh, request-review and the workflow agree on off/on | keep | #101; the only cross-reader test. Calls `request_review` with a run present, so it never waits |
| test_auto_merge_method_fails_when_the_variable_cant_be_read | `--method` exits 1, no output | keep | only test of that exit |
| test_auto_merge_reads_every_page_of_organization_variables | #101 finding 5: pagination | keep | bug regression (#101) |
| test_auto_merge_ignores_a_stale_confirmation_on_a_rulesets_only_branch | #101 finding 6 | keep | bug regression (#101) |
| test_auto_merge_still_trusts_the_confirmation_when_protection_cant_be_read | 403 on protection trusts CONFIRMED | keep | only test of that branch |
| test_bootstrap_with_auto_merge_off_drops_review_and_the_stale_confirmation | #101 findings 2, 6: full bootstrap run | keep | bug regression (#101) |
| test_bootstrap_with_auto_merge_off_leaves_no_confirmation_alone | no delete when no confirmation | keep | only test |
| test_bootstrap_dry_run_says_it_would_delete_the_confirmation | dry run changes nothing | keep | only test of `--dry-run` |
| test_bootstrap_requires_claude_review_and_drops_the_old_gate (2 cases) | claude-review required, old `review` dropped | merge | the `off` case repeats every assertion of test_bootstrap_with_auto_merge_off_drops_review_and_the_stale_confirmation; keep only the `merge` case. Saves one full bootstrap run, about 0.13 s |
| test_bootstrap_keeps_the_claude_review_status_when_auto_merge_is_off | #46 reversed #101: status kept when off | keep | #46 regression |
| test_auto_merge_refuses_the_old_review_check_as_the_gate | #101 finding 4 | keep | bug regression (#101) |
| test_auto_merge_never_merges_a_pr_that_changes_a_file_on_the_ci_approval_list | ADR 0001 #293: CI-list files block auto-merge | cheapen | 1.07 s: 11 script runs, one per path. Which paths are on the list is ci-changes.sh's business (tests/scripts/test_ci_changes.py covers its list and `--filter`). Here keep one listed path and one unlisted path (the wiring); saves about 0.8 s |
| test_review_posts_its_own_claude_review_status | #101 finding 4: status step order and states | keep | bug regression (#101); text check of the workflow, no setup |
| test_v0_10_0_upgrade_steps_match_the_scripts | v0.10.0 notes quote bootstrap/auto-merge text | unsure | frozen notes pinned to current script text, no issue cited. Settle: whether old notes are replayed |

Savings if every recommendation here is taken: ~0.9 s (basis: 9 fewer auto-merge.sh runs at about 0.09 s, plus one bootstrap run of 0.13 s).

## tests/scripts/test_agent_identity.py
What it covers: agent-identity.sh (token mint and cache, git credential helper, `env` output, gh wrapper pinning), agent-session.sh, and the runs-on expressions of every workflow (fork guard, light, heavy and deferred runners). Time: 4.0 s. Tests: 23 functions, 55 cases (one case per workflow file, 12 today, read from disk).

Cost note: the `agent_env` fixture runs `openssl genrsa 2048` plus `openssl rsa -pubout` for every test, 0.1-0.28 s each (setup shows 0.28, 0.16, 0.15, 0.13 s in full.txt). The runs-on expression tests do not use it. Make the key pair a `scope="session"` fixture and copy it into each tmp_path; only test_token_is_minted_with_a_valid_jwt_and_cached verifies the signature, the rest need only some key file.

| test | what it protects | verdict | why |
|---|---|---|---|
| test_one_identity_and_no_personas | #61: personas removed, one App | keep | #61; text check, no setup |
| test_token_is_minted_with_a_valid_jwt_and_cached | JWT valid (openssl verify), token cached | keep | only test of minting; needs the real key |
| test_token_fails_rather_than_printing_null | no token in the response gives an error, not "null" | keep | real failure mode (GitHub reply without a token) |
| test_git_credential_answers_only_for_github | helper answers for github.com only | keep | only test |
| test_env_makes_git_act_as_the_bot | `env` sets bot name and email | keep | only test |
| test_the_gh_wrapper_keeps_its_identity_when_xdg_config_home_moves | #235: wrapper pins its config | merge | with test_the_gh_wrapper_keeps_its_repo_in_another_checkout and test_git_credential_keeps_its_identity_when_xdg_config_home_moves: all call `wrapper()` once; one test with three assertions saves two fixtures and two `env` runs (about 0.8 s) |
| test_the_gh_wrapper_keeps_its_repo_in_another_checkout | wrapper keeps its repo in another dir | merge | see above |
| test_git_credential_keeps_its_identity_when_xdg_config_home_moves | #235: helper pins its config | merge | see above |
| test_the_gh_wrapper_mints_no_token_for_calls_that_make_no_api_call (3 cases) | no token for `gh`, `--version`, `--help` | cheapen | 0.59 s: each case regenerates the key and re-runs `env`; a session-scoped key (see the cost note) does most of it, or loop over the args in one test |
| test_env_rejects_options | `env --persona build` exits 1 | cut | `--persona` was removed in #61; nobody sends it (grep of .sdlc and .github finds no caller), and test_one_identity_and_no_personas already asserts the string is gone from both scripts |
| test_env_without_setup_falls_back_to_the_person | no config: empty output, "acts as you" | keep | only test of the unconfigured case |
| test_agent_session_starts_claude_with_the_identity | agent-session.sh starts claude with the identity | keep | only test of agent-session.sh |
| test_each_repo_has_its_own_apps | an App for o/r is not used for another repo | keep | only test of the per-repo config |
| test_workflows_guard_against_agent_loops | no agent loops: bot comments ignored, no `*` allowed bots | keep | security wiring (#82, #142); text check |
| test_runs_on_sends_only_the_repo_own_code_to_sdlc_runner (7 cases) | fork code never goes to the self-hosted runner | keep | security, only test of RUNS_ON; pure evaluation, near 0 s |
| test_heavy_jobs_use_sdlc_runner_heavy_then_sdlc_runner (8 cases) | #222 heavy label choice | keep | #222 |
| test_heavy_jobs_keep_the_fork_guard (3 cases) | heavy jobs also ignore forks | keep | security, only test |
| test_a_deferred_ci_check_takes_the_light_runner (5 cases) | #236: deferred check does not take the heavy runner | keep | bug regression (#236) |
| test_every_job_runs_on_sdlc_runner_with_the_fork_guard (12 cases, one per workflow file) | every job's runs-on matches the expected expression | keep | only guard that a new job gets the guard; reads the file, near 0 s |
| test_every_variable_the_synced_workflows_read_is_listed_by_the_sync | sync lists every `vars.X` the workflows use | keep | only guard of the sync allowlist (CI runner lockdown) |
| test_sdlc_runner_heavy_is_documented | settings.md and runner doc mention SDLC_RUNNER_HEAVY | unsure | docs-mention check, no issue cited, 0 s. Settle: whether anyone reads settings.md as a source of truth (a doc test elsewhere may check every variable); cut if a generic settings-doc check exists |
| test_sessions_in_two_repos_keep_their_own_gh_wrapper | #358: one wrapper per repo | keep | bug regression (#358) |
| test_the_wrapper_never_wraps_another_repos_wrapper | wrapper finds the real gh behind another wrapper | keep | only test of that; 0.14 s |

Savings if every recommendation here is taken: ~1.8 s (basis: session-scoped RSA key saves about 0.12 s on each of the 14 tests that pay for it in times.json, about 1.4 s; the merged wrapper tests about 0.4 s; the cut test 0.07 s).

# Audit D: 14 script test files

Timings are from file-times.txt (setup + call + teardown per file) and times.json. Verdict words follow the brief. Two cross-file notes first:

- Executable-bit tests: tests/scripts/test_pr_check_target.py, test_consumer_trial.py, test_ci_changes.py and test_backlog_labels.py each hold a one-script `git ls-files -s` check (13 files in tests/scripts have one). One generic test over `.sdlc/scripts/*` and `scripts/*` would replace them. The cost is near 0 s; the gain is less code. I marked these rows "merge" and named the siblings.
- Settings-row checks: five tests grep a `| \`VAR\` |` row out of `.sdlc/docs/settings.md` (test_plan_amends x2, test_local_check, test_fast_path_title, test_main_docs_only, test_check_after_review). One generic test (every `vars.X` the synced workflows read has a settings row) would carry them all. test_agent_identity.py already does half of this for the sync list.

## tests/scripts/test_pr_check_target.py
What it covers: `pr-check-target.sh` picks the make target for a PR (check, a lighter target, or validate for a docs-only PR), and the workflow steps that run it. Time: 3.2 s. Tests: 21 functions, 42 cases.

| test | what it protects | verdict | why |
|---|---|---|---|
| test_the_target_defaults_to_check (3 cases) | unset, empty and set value of SDLC_PR_CHECK_TARGET (#244) | keep | Only test of the default; CI hits it on every PR. |
| test_a_value_that_isnt_a_target_name_fails_before_make_runs (6 cases) | shell-injection guard on a repo variable | keep | A security gate on user-set input. Six strings test one regex; cheap (0.03 s), so leave them. |
| test_a_target_the_makefile_lacks_fails_naming_the_variable | clear error for a typo in the variable | keep | Only test of that message; a user hits it. |
| test_finding_the_target_runs_no_recipe | looking up the target never runs a recipe | keep | Only test of the `make -q` trick; running a recipe in the lookup would run the whole build twice. |
| test_the_script_arrives_executable | script is 100755 (CLAUDE.md known mistake) | merge | Same check as test_consumer_trial.py::test_the_script_is_executable_in_git and test_ci_changes.py::test_it_is_synced_and_executable. One generic test covers all. |
| test_ci_runs_full_check_on_main_and_the_target_on_a_pr (4 cases) | push runs `check FULL=1`, PR runs the chosen target (#165, #244) | keep | Only test of the CI step's mode switch. |
| test_ci_fails_a_bad_target_without_running_make | CI step fails on a bad target | merge | test_check_after_review_runs_the_target asserts the same bad-target failure, and the script-level tests above cover the script. Fold into one of them. |
| test_check_after_review_runs_the_target | check-after-review step runs the target and fails on a bad one | keep | Only test of that workflow's step. |
| test_the_variable_reaches_the_script_through_env_only (2 cases) | env wiring; no `${{` in the run script (injection) | keep | Wiring and a security rule; only test of it. |
| test_a_docs_only_pr_runs_validate (3 cases) | docs-only PR runs `make validate` (#343) | keep | Only test of the docs-only path. Each case builds a repo (0.15 s); needed because the merge commit differs. |
| test_a_pr_with_anything_else_runs_the_normal_target (3 cases) | any code file makes the PR run the normal target | keep | Only test of the negative side, including nested markdown as code. |
| test_only_the_prs_own_changes_count_not_the_bases | base moving does not turn docs-only into code | keep | Only test of the merge-parent diff. |
| test_a_docs_only_pr_runs_the_projects_docs_target | SDLC_PR_DOCS_TARGET (#343) | keep | Only test of the setting. |
| test_a_code_pr_still_runs_the_pr_tier | docs target does not leak to code PRs | keep | Only test of that combination. |
| test_the_skip_is_on_unless_set_off (3 cases) | unset, empty and "on" all mean on | cheapen | Three git repos for three runs of one script on one input shape. Build one repo and call the script three times; saves about 0.3 s. |
| test_off_runs_the_normal_target_for_a_docs_only_pr | SDLC_PR_DOCS_SKIP=off (#343) | keep | Only test of off. |
| test_a_skip_value_it_doesnt_know_fails_naming_the_variable (4 cases) | unknown value fails rather than guessing | cheapen | Four repos for one `case` branch. One repo, loop over the values: saves about 0.3 s. Keep "yes" and "OFF" at least (the case-sensitivity trap). |
| test_a_bad_docs_target_fails_naming_the_variable (2 cases) | bad SDLC_PR_DOCS_TARGET fails | keep | Only test of the docs-target guard. |
| test_a_checkout_that_isnt_a_pr_merge_runs_the_normal_target | a local run is not judged docs-only | keep | Only test; a developer hits it. |
| test_ci_runs_validate_for_a_docs_only_pr | CI job end to end for docs-only | keep | Only test of the CI step on the docs path. |
| test_check_after_review_runs_validate_for_a_docs_only_pr | same for the check-after-review step, plus off | keep | Only test of that step on the docs path. |

Savings if every recommendation here is taken: ~0.7 s (basis: the three per-case repo builds in test_the_skip_is_on_unless_set_off and the skip-value test, about 0.15 s each, minus a few calls; the bad-target and exec-bit merges are near 0).

## tests/scripts/test_consumer_trial.py
What it covers: `scripts/consumer-trial.sh` (sync, check, pr, close) against a stub consumer and fake gh, plus the release workflow's trial gate and the notes line. Time: 2.4 s. Tests: 20 functions, 25 cases.

| test | what it protects | verdict | why |
|---|---|---|---|
| test_the_script_is_executable_in_git | 100755 mode | merge | Duplicate of the other per-script exec-bit tests (see the note at the top). |
| test_sync_pins_mains_sha_and_commits_it_on_a_trial_branch_in_a_fresh_clone | sync pins the SHA, commits on a trial branch (#200) | keep | Only test of the main path of every release trial. |
| test_sync_takes_a_tag_or_a_commit | sync accepts a tag or a short SHA | keep | Only test; the release skill passes either. |
| test_sync_refuses_a_ref_that_isnt_there | bad ref leaves nothing behind | keep | Only test of the clean-up. |
| test_sync_finds_an_older_layouts_sync_script | consumer main still on the pre-#133 layout (scripts/sync-sdlc.sh) | keep | Only test. jobhunt-app's main was on v0.8.0 as of 3 Dec (memory handoff), so the old layout still exists in the field. |
| test_a_sync_that_stops_keeps_the_folder_for_resolving | conflict leaves the folder to resolve | keep | Only test of the failure path. |
| test_sync_says_when_upgrade_steps_are_pending | upgrade-pending.md is surfaced | keep | Only test; the release skill reads that message. |
| test_sync_says_when_the_trial_pr_will_get_no_ai_review (2 cases) | warns when the sync changes a review workflow (#292) | keep | Bug regression for #292. |
| test_sync_says_nothing_when_the_consumers_main_reviews_from_main | no warning once main reviews from main (ADR 0001, #293) | keep | Only test of the ADR 0001 exemption. |
| test_sync_says_nothing_about_the_review_when_no_review_workflow_changes | no warning for unrelated workflows | merge | Add as a third case of test_sync_says_when_the_trial_pr_will_get_no_ai_review (same fixture, opposite assertion). |
| test_check_runs_setup_and_check_and_keeps_the_log | check step order and log | keep | Only test of `check`. |
| test_check_fails_when_the_consumers_check_fails | failure message and exit | keep | Only test of the failing path. |
| test_pr_pushes_the_branch_and_opens_one_do_not_merge_pr_the_review_runs_on | pr step: push, one non-draft PR, trial line; second call reuses | keep | Only test; the trial line feeds the release gate. |
| test_close_closes_the_pr_deletes_its_branch_and_the_folder | close with a PR | keep | Only test. |
| test_close_without_a_pr_only_removes_the_folder | close with no PR | keep | Only test. |
| test_steps_refuse_a_folder_that_sync_didnt_make (3 cases) | check, pr and close refuse a folder `sync` didn't make (close would delete it) | keep | Safety guard on a destructive step; three steps share `load()`, so one case would prove the function, but each step must call it. Cheap. |
| test_no_step_prints_usage | usage exit 2 | keep | Only test of usage; cheap (0.01 s). |
| test_a_real_release_needs_a_trial_result (3 cases) | release.yml gate: real release needs a trial line, dry run does not (#200) | keep | Bug regression for #200; only test of the gate. |
| test_a_real_release_fails_when_the_trial_is_of_another_commit | trial must name the released commit | keep | Only test of the SHA match. |
| test_the_trial_result_goes_in_the_notes | trial line in the release notes | keep | Only test of the notes section. |

Savings if every recommendation here is taken: ~0.1 s (basis: two merges; the fixture builds three git repos per test, about 0.1 s, and every test needs them).

## tests/scripts/test_plan_amends.py
What it covers: a build PR amending its plan (#174: PR title rule, descopes approval, review carry-forward on update-branch merges) and a handful of workflow wiring checks. Time: 1.9 s. Tests: 19 functions, 34 cases.

| test | what it protects | verdict | why |
|---|---|---|---|
| test_pr_title_lets_a_build_pr_amend_its_plan_when_the_repo_opts_in (13 cases) | title and body rules for plan amendments (#174) | keep | Only test of the rule; bash only, about 0.03 s a case. |
| test_pr_title_asks_for_the_plan_changes_section | error message for a missing section | merge | Same input as the "no section" case above; add the message assert to that case. |
| test_pr_title_keeps_the_fast_path_with_amendments_on | bug fast path unaffected | keep | Only test of that interaction. |
| test_plan_changes_wait_for_a_persons_reply | bot reply does not approve a plan change | keep | Only test; a rule that a person must approve. |
| test_one_reply_approves_every_plan_change | one reply approves all (#174) | keep | Only test. |
| test_plan_changes_sent_back_wait_for_a_re_review | "No" reply sends it back | keep | Only test. |
| test_descopes_status_clears_a_plan_change_once_approved | status job clears on approval | keep | Only test of the status script on plan changes. |
| test_build_amends_plan_is_wired_through_ci_the_rules_and_the_skill | the variable reaches the title job, review, REVIEW.md lead-in, skill, settings | unsure | The env wiring and the lead-in that descopes-decided.sh reads are wiring (keep). The skill and settings.md wording asserts are prose. Settle it with the generic settings-row test suggested above; then keep only the first four asserts. |
| test_descopes_skip_a_bots_review_as_well_as_its_comments | descopes job ignores bot reviews (#189) | keep | Bug regression for #189; only test. |
| test_runner_docs_warn_about_old_pull_refs_and_secret_scans | a doc contains two phrases | cut | Asserts prose in `.sdlc/docs/self-hosted-runner.md`; nothing reads that text. CLAUDE.md says to test rules through markers, not wording. The docs-only check does not need it. |
| test_the_check_job_keeps_a_projects_reports | report upload step stays (#188) | keep | Bug regression for #188 (a consumer's edit lost on sync). |
| test_check_after_review_runs_no_action_after_pr_code | no action after PR code in a privileged job | keep | Security rule; only test. |
| test_update_branch_needs_a_review_when_main_changed_a_file_the_pr_changes | #193 clash case | keep | Bug regression (PR #193). |
| test_update_branch_keeps_the_review_when_main_changed_other_files | keep review after update-branch | cut | The base_merge fixture already has main changing other.py (M), and tests/scripts/test_review_carry_forward.py::test_a_merge_of_the_base_with_the_same_diff_keeps_the_review asserts the same success on it. |
| test_two_update_branch_merges_in_a_row_keep_the_review | two merges in a row | keep | Only test of the chained case. |
| test_a_conflict_resolved_by_hand_needs_a_review | hand-resolved conflict | keep | Only test of that case. |
| test_a_merge_of_a_branch_that_isnt_the_base_needs_a_review | merge of a side branch | keep | Only test. |
| test_review_carry_forward_can_be_turned_off (4 cases) | SDLC_REVIEW_CARRY_FORWARD None, on, "", off | merge | The None case is the default and equals test_review_carry_forward.py::test_a_merge_of_the_base_with_the_same_diff_keeps_the_review. Keep "on" or "", and "off". Saves two ~0.1 s cases. |
| test_review_carry_forward_is_a_documented_repo_variable | workflow env and settings row | merge | Fold into the generic settings-row test; the env line is wiring (keep that assert). |

Savings if every recommendation here is taken: ~0.4 s (basis: the cut test 0.14 s, two carry cases ~0.2 s, small merges).

## tests/scripts/test_github_answers.py
What it covers: how `agent-identity.sh` copes with GitHub's answers (not installed, bad credentials, outages, doctor, rekey). Time: 7.5 s. Tests: 17 functions, 17 cases.

Cost note: every test uses the `agent_env` fixture (tests/scripts/conftest.py), which runs `openssl genrsa 2048` and `openssl rsa -pubout` for each test. The five rekey tests also run a third `genrsa` in `file_keyed`. RSA generation is about 0.15 s each. A session-scoped key (generated once, copied in) would cut most of this file's 7.5 s. The call phases are 0.2 to 0.6 s each; the rest is fixtures. Every row below is "cheapen" for that reason unless stated.

| test | what it protects | verdict | why |
|---|---|---|---|
| test_app_not_installed_says_where_to_install_it | 404 on installation gives the install link | cheapen | Right test (user hits it); fresh RSA key per test, use a shared key. |
| test_rejected_credentials_point_to_doctor | 401 points to `doctor` | cheapen | Same; shared key. |
| test_clock_skew_is_called_out | iat error says the clock is wrong | cheapen | Same; could also be a second case of the test above (same 401 path, different body). |
| test_suspended_installation_explained | 403 suspended message | cheapen | Same; shared key. |
| test_outages_and_timeouts_are_retried | 502 and timeout are retried | cheapen | Same; shared key. SDLC_RETRY_DELAY is already 0. |
| test_gives_up_after_three_tries | three tries then a clear error | cheapen | Same; shared key. |
| test_weird_replies_fail_clearly | non-JSON replies fail with a message | cheapen | Same; shared key. The input comes from a proxy page in practice, so it can happen. |
| test_doctor_walks_every_link | doctor happy path | cheapen | Same; shared key. |
| test_doctor_on_rejected_key_explains_rekey | doctor suggests rekey | cheapen | Same; shared key. |
| test_doctor_on_mismatched_key_and_app | key of another App | cheapen | Same; shared key. |
| test_doctor_on_missing_install_gives_the_link | doctor 404 | cheapen | Same; overlaps test_app_not_installed_says_where_to_install_it (token vs doctor path), so keep both. Shared key. |
| test_doctor_without_config_says_create_or_use | no config message | cheapen | Needs no key at all: it never reads one, so skip openssl for this test. |
| test_rekey_without_a_key_explains_how_to_get_one | rekey needs --key | cheapen | `file_keyed` makes an extra key it does not use here. |
| test_rekey_needs_confirmation | rekey needs --yes | cheapen | Same; shared key. |
| test_rekey_refuses_a_key_github_rejects | rejected new key changes nothing | cheapen | Same. |
| test_rekey_refuses_another_apps_key | other App's key refused | cheapen | Same. |
| test_rekey_replaces_the_key_and_says_what_next | rekey end to end | cheapen | Same; the only success test of rekey. |

Savings if every recommendation here is taken: ~3.5 s (basis: 17 `agent_env` setups at ~0.15 s of key generation, plus 5 extra `genrsa` in `file_keyed`, minus a small copy cost). The same fixture serves test_agent_identity.py and others, so the saving is larger across the suite.

## tests/scripts/test_plan_first.py
What it covers: `check-plan-first.sh`, the CI gate that code needs a committed plan (#44, #160, #185, #395). Time: 3.4 s. Tests: 14 functions, 31 cases.

| test | what it protects | verdict | why |
|---|---|---|---|
| test_plan_first_fails_a_change_branch_with_code_and_no_plan (3 cases) | build, plan, fix prefixes need a plan (#44) | keep | Only test of the core rule. |
| test_plan_first_passes_once_the_plan_is_in_the_tree | plan present passes | keep | Only test of the pass path. |
| test_plan_first_holds_a_milestone_branch_like_its_build_branch | `-m7` suffix (#395) | keep | Bug regression for #395. |
| test_plan_first_doesnt_ask_a_milestone_pr_to_mark_the_change_done | milestone PR need not set done | keep | Only test of the milestone exception. |
| test_plan_first_passes_artifacts_and_docs (3 cases) | plan PRs, docs and empty file lists pass | keep | Only test; "nothing" (empty list) is a real call for a PR that changes no files. |
| test_plan_first_counts_nested_markdown_as_code | src/README.md is code | keep | Only test of that rule. |
| test_plan_first_allows_the_bug_fast_path_only_on_build | fast path (#148) | keep | Only test of the fast path in this script. |
| test_plan_first_skips_branches_that_arent_a_change (4 cases) | non-change branches pass | keep | Only test. The empty-branch case cannot come from CI (HEAD_REF is always set); drop that one case if trimming (about 0.1 s). |
| test_the_pr_title_job_runs_the_plan_check | workflow wiring (main's CLAUDE.md, #160) | keep | Wiring; only test. |
| test_plan_first_refuses_the_fast_path_when_the_repo_turns_it_off (3 cases) | `Bug path: full` (#160) | keep | Bug regression for #160. |
| test_plan_first_keeps_the_fast_path_unless_full_is_set (3 cases) | near-miss lines do not turn it off | keep | Only test of the anchoring. |
| test_plan_first_reads_the_claude_md_ci_gives_it | CI passes main's CLAUDE.md (#160) | keep | Security rule; only test. |
| test_plan_first_fails_a_change_branch_without_its_number (4 cases) | `build/z` without the number (#185) | keep | Bug regression for #185. Four prefixes use one code path; two would do (saves ~0.2 s). |
| test_plan_first_leaves_other_unnumbered_branches_alone (4 cases) | near-miss unnumbered branches pass | keep | Only test of the false-positive side of #185. |

Savings if every recommendation here is taken: ~0.3 s (basis: dropping the empty-branch case and two prefix cases at ~0.1 s each). Per case cost is the script (~0.1 s), not setup.

## tests/scripts/test_ci_changes.py
What it covers: `ci-changes.sh`, the files on ADR 0001's approval list that a PR changes, and the digest that decides whether an approval still counts (#293, #307, #316, #333). Time: 1.1 s. Tests: 14 functions, 14 cases.

| test | what it protects | verdict | why |
|---|---|---|---|
| test_lists_only_changed_files_on_the_approval_list | on-list vs off-list files | keep | Only test of the list. |
| test_a_deleted_or_renamed_file_counts_on_both_sides | rename and delete count | keep | Only test; a rename out of the list is an attack path. |
| test_nothing_on_the_list_prints_nothing | empty output and digest | keep | Only test. |
| test_compares_from_the_fork_not_mains_later_commits | merge-base diff | keep | Only test. |
| test_the_digest_changes_with_the_ci_diff_only | digest ignores product edits, tracks CI edits | keep | Only test of the digest's scope. |
| test_an_update_from_main_that_leaves_the_prs_lines_alone_keeps_the_digest | update-branch keeps the approval (#316) | keep | Bug regression for #316. |
| test_a_change_to_the_prs_own_line_changes_the_digest | a new edit to the PR's line asks again | merge | Same assertion as the last step of test_the_digest_changes_with_the_ci_diff_only ("same file again"). Add the line-15 edit there. |
| test_the_same_line_moved_to_another_place_changes_the_digest | moved line changes digest (PR #333 review) | keep | Bug regression (PR #333). |
| test_an_edit_on_main_next_to_the_prs_line_asks_again | documents the fail-safe cost | keep | Only test of the 3-line-context behaviour. |
| test_a_binary_file_on_the_list_changes_the_digest_with_its_content | binary files hash by content | keep | Only test. |
| test_bad_usage_and_unknown_commits | exit 2 and 3 | keep | The workflow reads the exit codes; cheap (0.02 s). |
| test_it_is_synced_and_executable | synced and 100755 | merge | Exec-bit part is the generic one (see top). Keep the `synced()` call (sync manifest). |
| test_filter_reads_paths_on_stdin | `--filter` mode | keep | Only test; the pr-title job pipes into it. |
| test_a_name_git_would_quote_is_still_on_the_list | quoted names (PR #307) | keep | Bug regression (PR #307). |

Savings if every recommendation here is taken: ~0.1 s (basis: one merged test at ~0.1 s; the rest is git plumbing the script needs).

## tests/scripts/test_check_tests_first.py
What it covers: `check-tests-first.sh` (#340): a fast-path bug PR's failing test must be committed before the fix, unless the PR body says otherwise. Time: 0.3 s. Tests: 14 functions, 29 cases.

| test | what it protects | verdict | why |
|---|---|---|---|
| test_it_applies_to_a_fast_path_bug_and_prints_its_slug | `applies` on a fast-path bug | keep | Bug regression for #340; only test. |
| test_it_doesnt_apply_off_the_bugs_build_branch (6 cases) | branches it must not apply to | keep | Only test; pure bash, 0.01 s. |
| test_it_doesnt_apply_once_the_bug_has_a_plan | full-path bug not gated | keep | Only test. |
| test_it_doesnt_apply_without_the_bug_and_its_spec (2 cases) | missing bug.md or spec.md | keep | Only test. |
| test_tests_committed_before_the_fix_pass | happy path | keep | Only test. |
| test_a_checkpoint_holding_the_tests_and_the_fix_fails | checkpoint commit fails with the guidance message | keep | Only test of the message CI shows. |
| test_no_test_first_commit_fails (4 cases) | wrong order, mixed commit, other slug, no slug | keep | Only test of the order rule. |
| test_the_body_section_stands_in_for_the_order (2 cases) | `## ` and `### ` headings | keep | Only test. |
| test_only_a_heading_counts (3 cases) | mid-line mention does not count | keep | Only test of the anchoring. |
| test_a_pr_that_changes_no_code_passes (4 cases) | docs-only PRs pass | keep | Only test. |
| test_commits_before_the_tests_that_change_no_code_dont_break_the_order | docs commit before the test | keep | Only test. |
| test_the_test_file_rule_is_tests_lockeds | one is_test_path rule for two scripts | keep | Drift guard between two scripts; only test of it. |
| test_it_reads_what_git_log_prints | real `git log` output feeds the check | keep | Only test with real git; the one integration case. |
| test_the_pr_title_job_runs_the_check_on_fast_path_bugs_only | workflow wiring | keep | Wiring (pipefail, merges excluded, body file); only test. |

Savings if every recommendation here is taken: 0 s (basis: the whole file takes 0.3 s and one test uses git).

## tests/scripts/test_backlog_labels.py
What it covers: `scripts/backlog-labels.sh` (#204), the maintainer's priority, impact and effort labels, against a Python fake `gh`. Time: 4.4 s. Tests: 14 functions, 21 cases.

Cost note: the fake `gh` is a Python script. Each `gh` call starts an interpreter (about 50 ms), and `labels` makes about 18 calls (PATCH then POST for each of nine labels). Both `labels` tests spend about 1 s each on that.

| test | what it protects | verdict | why |
|---|---|---|---|
| test_labels_creates_the_nine_and_updates_them_on_a_second_run | create then update | cheapen | Right; two runs of 9 labels at ~50 ms a Python start. A bash fake `gh` (or assert on fewer labels) would cost ~0.2 s. |
| test_labels_fails_when_a_label_cant_be_made | a failing label fails the command | cheapen | Same cost (~1 s) for one assertion; fail only on the first label so the script is stopped early, or use the bash fake. |
| test_list_shows_each_open_issue_and_leaves_out_pull_requests | `list` output | keep | Only test of `list`. |
| test_set_gives_a_first_priority_without_a_comment | first priority, no comment | keep | Only test. |
| test_set_replaces_each_category_and_keeps_other_labels | replace and keep unrelated labels | keep | Only test. |
| test_a_changed_priority_needs_a_reason | reason required | keep | Only test of the guard. |
| test_a_changed_priority_is_commented_with_its_reason | comment text | keep | Only test. |
| test_the_comment_is_signed_as_the_agent_under_its_identity | signature line | keep | Only test of the agent-identity signing here. |
| test_two_priorities_are_cleaned_up_to_one | duplicate priorities cleaned | keep | Only test; a real state of the backlog (see `list` test). |
| test_set_refuses_a_value_it_doesnt_know (4 cases) | argument validation | keep | A person (or Claude) types these; it also asserts nothing is sent. Cheap. |
| test_set_fails_on_an_issue_it_cant_read | unreadable issue | keep | Only test. |
| test_a_failed_label_change_fails_and_says_so | failed DELETE stops, no comment | keep | Only test of the ordering (no comment after a failure). |
| test_usage_on_a_wrong_call (3 cases) | usage exit 2 | keep | Only test; cheap. |
| test_the_backlog_skill_lives_in_this_repos_own_skills_and_runs_the_script | skill is framework-only and calls the script | merge | The 100755 assert duplicates the generic exec-bit check. Keep the "not in .sdlc/claude/skills" part (only test of it). |

Savings if every recommendation here is taken: ~1.5 s (basis: the two `labels` tests, 1.37 s + 1.06 s, down to about 0.3 s together with a bash fake; the `set` tests use 3 to 6 calls each and would save ~0.1 s each).

## tests/scripts/test_tooling_path.py
What it covers: the tooling path (#221): `check-plan-first.sh`, `check-pr-title.sh` and `spec-pr.sh pending` for a `Kind: tooling` change. Time: 4.9 s. Tests: 13 functions, 32 cases.

| test | what it protects | verdict | why |
|---|---|---|---|
| test_a_tooling_change_inside_the_allowlist_passes (5 cases) | allowlist matching, files and folders | keep | Only test of the allowlist; `Makefile/inner` documents the entry rule. ~0.12 s a case: the script, not setup. |
| test_a_tooling_change_says_which_paths_held_it | pass message | keep | Only test of the message. |
| test_a_tooling_change_outside_the_allowlist_fails (4 cases) | allowlist violations incl. prefix traps | keep | Only test of the failing side. |
| test_a_long_list_of_outside_paths_is_cut_short | message shows three paths and an ellipsis | merge | Cosmetic; add `src/a.py ... src/e.py` as a fifth case of the test above. |
| test_without_a_tooling_paths_line_the_path_is_off (3 cases) | no line, empty line, no file | keep | Only test of the off state. |
| test_the_allowlist_comes_from_mains_claude_md_not_the_prs | a PR cannot widen its own allowlist | keep | Security rule; only test. |
| test_a_tooling_change_still_needs_its_plan | plan still required | keep | Only test. |
| test_a_feature_is_untouched_by_the_allowlist | marker in a comment is not tooling | keep | Only test. |
| test_the_lines_last_value_wins_and_a_list_marker_is_allowed | last line wins, `- ` prefix | keep | Only test. |
| test_a_tooling_pr_is_titled_chore_or_ci_with_its_slug (11 cases) | title rule | keep | Only test of the tooling title rule; the cases are distinct rules (type, scope, spec, two changes). |
| test_a_mistitled_tooling_pr_is_told_the_title_to_use | guidance message | keep | Only test. |
| test_a_feature_with_intent_plan_and_code_is_not_the_tooling_path | feature stays on the normal rule | keep | Only test of the title side. |
| test_spec_pr_pending_skips_a_tooling_change | no spec generated for a tooling intent | keep | Only test of `spec-pr.sh`'s skip. Uses the `spec_repo` fixture (bare remote plus work repo, 0.5 s); that is needed. |

Savings if every recommendation here is taken: ~0.1 s (basis: one merged test). The file's 4.9 s is 32 script runs at ~0.1 s, and no case is a duplicate.

## tests/scripts/test_tests_locked.py
What it covers: `tests-locked.sh` (bug fixes lock their failing tests), `agent-session.sh`, and two `agent-identity.sh use/setup` tests that sit here by accident. Time: 1.5 s. Tests: 12 functions, 12 cases.

| test | what it protects | verdict | why |
|---|---|---|---|
| test_bug_tests_stay_editable_until_the_failing_test_is_committed | lock starts at the test commit | keep | Only test of the lock trigger. |
| test_only_the_failing_test_files_are_locked | lock covers only that commit's files | keep | Only test of the scope. |
| test_features_are_not_locked_by_a_test_commit | features never locked | keep | Only test. |
| test_explicit_setting_wins | SDLC_LOCK_TESTS overrides | keep | Only test of "0"; the "1" half overlaps test_only_the_failing_test_files_are_locked but is cheap. |
| test_change_can_be_named_explicitly | SDLC_CHANGE | keep | Only test. |
| test_a_later_commit_by_another_type_does_not_lock | non-test commit | keep | Only test. |
| test_agent_session_locks_tests_for_a_bug_fix | session start message | keep | Only test of the user-visible message. |
| test_every_session_loads_the_agent_identity | settings.json and hooks.tsv wire the SessionStart hook | merge | The settings.json half is the same as the all-events check in tests/test_hooks.py (around line 296). Move the `hooks.tsv` row assert there. |
| test_session_hook_is_a_no_op_without_setup | hook does nothing unconfigured | keep | Only test; a fresh consumer hits it. |
| test_repos_share_one_app_and_one_key_with_use | `use` shares one App | cheapen | Right; belongs in test_agent_identity.py. Fresh RSA key per test via `agent_env` (see test_github_answers.py). |
| test_use_and_setup_refuse_to_replace_an_existing_config | no silent overwrite | cheapen | Same. |
| test_a_worktree_named_by_the_number_locks_too | worktree named `0003` | keep | Only test of the worktree match. |

Savings if every recommendation here is taken: ~0.4 s (basis: two `agent_env` setups at ~0.2 s).

## tests/scripts/test_review_current.py
What it covers: `review-current.sh` (#46), which marks pushed commits as not reviewed and cancels stale review runs. Time: 0.9 s. Tests: 12 functions, 14 cases.

| test | what it protects | verdict | why |
|---|---|---|---|
| test_review_current_marks_commits_after_the_review_as_not_reviewed | pending status with the message (jobhunt-app#7) | keep | Bug regression for jobhunt-app#7. |
| test_review_current_counts_one_commit_without_a_plural | "1 commit" wording | merge | Cosmetic; add the `[1, 2]` input as a second assert in the test above. |
| test_review_current_uses_the_newest_review_status_of_each_commit | newest status wins | keep | Only test. |
| test_review_current_says_when_nothing_was_reviewed | no review at all | keep | Only test. |
| test_review_current_leaves_a_commit_that_has_a_review_status (3 cases) | running or finished review owns the commit | keep | Only test. |
| test_review_current_fails_when_it_cant_post | post failure exits 1 | keep | Only test. |
| test_a_push_cancels_pull_request_target_reviews_of_older_commits_by_name | ADR 0001 cancel by run name | keep | Only test; guards `#70` vs `#7`. |
| test_a_push_cancels_only_reviews_of_its_branchs_older_commits | cancel scope | keep | Only test. |
| test_nothing_is_cancelled_when_it_shouldnt_be | three no-cancel cases | keep | Only test. |
| test_a_cancel_that_fails_doesnt_fail_the_push | cancel is best effort | keep | Only test. |
| test_review_current_usage | exit 2 on a missing or non-numeric PR | cut | Only callers are sdlc-claude-review.yml (`"$PR" "$HEAD_SHA"` from the event) and the tests; the workflow cannot send a missing or non-numeric PR. grep of non-test callers confirms. Saves 0.01 s. |
| test_unreviewed_pushes_are_marked_when_the_review_doesnt_run | workflow condition and permissions | keep | Wiring (the exact complement of the review job's condition); the `synced()` loop at the end duplicates tests/test_scenario.py line 1429 (same script list), so drop only that loop. |

Savings if every recommendation here is taken: ~0.05 s (basis: one cut test and one merge, both cheap).

## tests/scripts/test_release_notes.py
What it covers: `scripts/release-notes.sh` (grouping, hand-written notes, breaking changes need upgrade steps, #20), plus two `bootstrap-github.sh --print-protection` tests that sit here by accident. Time: 1.2 s. Tests: 12 functions, 13 cases.

| test | what it protects | verdict | why |
|---|---|---|---|
| test_release_notes_group_by_type | sections, order, links | keep | Only test of the notes layout. |
| test_release_notes_include_the_versions_hand_written_notes | hand-written notes included, older ones not | keep | Only test. |
| test_a_breaking_release_without_upgrade_steps_fails | breaking needs steps (#20) | keep | Bug regression for #20. |
| test_a_breaking_change_in_the_body_needs_upgrade_steps_too | BREAKING CHANGE footer | keep | Only test of the footer form. |
| test_notes_without_upgrade_steps_dont_count_for_a_breaking_release | other notes do not satisfy the rule | merge | Same rule as test_a_breaking_release_without_upgrade_steps_fails with a different notes file; add as a second case (saves one repo). |
| test_a_breaking_release_with_upgrade_steps_is_released | success with steps | merge | test_release_notes_group_by_type already runs a `feat!:` release with an Upgrade steps note through `_notes()`, which asserts exit 0. Add the "1. Rename it." assert there. |
| test_a_release_without_breaking_changes_needs_no_upgrade_steps | non-breaking needs no steps | cut | test_release_notes_omit_empty_sections runs a release with only a `fix:` commit through `_notes()`, which asserts exit 0. Same input. |
| test_release_notes_omit_empty_sections | empty sections left out | keep | Only test. |
| test_release_notes_first_release_has_no_compare_link | first release | keep | Only test. |
| test_merge_commits_after_the_first_are_parsed | merge-commit titles | keep | Only test of the second-merge parse. |
| test_bootstrap_protection_modes (2 cases) | branch protection per mode (#46) | keep | Only test of enforce_admins, strict and approval counts; sits in the wrong file (belongs in test_bootstrap.py or test_auto_merge.py). |
| test_bootstrap_defaults_to_solo_and_rejects_unknown_mode | default mode, bad mode exits 2 | keep | Only test. Could be a case of the one above (saves 0.05 s). |

Savings if every recommendation here is taken: ~0.2 s (basis: one cut and two merges, each a git repo at ~0.1 s).

## tests/scripts/test_local_check.py
What it covers: `local-check.sh` and `make local-check` (#253): the `Local check:` line in CLAUDE.md names the targets; coverage runs locally only when named. Time: 0.5 s. Tests: 12 functions, 20 cases.

| test | what it protects | verdict | why |
|---|---|---|---|
| test_without_the_line_it_runs_check_then_coverage | default | keep | Only test of the default. |
| test_without_the_line_or_a_coverage_target_it_runs_check | no coverage target | keep | Only test. |
| test_a_line_runs_only_what_it_names_and_leaves_coverage_to_ci (4 cases) | line forms; coverage left to CI | keep | Rule holder: `build.coverage` in .sdlc/docs/rules.md. Never cut. |
| test_a_line_that_names_coverage_runs_it_in_order | coverage named runs in order | keep | Only test. |
| test_targets_prints_what_it_would_run_without_running_it | `--targets` | keep | Only test. |
| test_a_failing_target_stops_the_check | stop on first failure | keep | Only test. |
| test_a_bad_line_fails_naming_the_setting (6 cases) | typo, injection, self-reference, empty line | keep | A person writes the line, and it feeds make. Cheap (0.18 s for twelve runs). |
| test_validate_passes_a_good_line_or_none | `--validate` accepts good lines | merge | test_validate_fails_on_a_bad_line_naming_the_setting asserts `sdlc check` passes on a good line and on none, which runs the same validate. |
| test_the_last_line_wins | last line wins | keep | Only test. |
| test_usage | `--run` exits 2 | cut | Callers (sdlc.mk `local-check`, the `sdlc check` validate) pass no argument or `--validate`/`--targets`; nobody sends `--run`. grep of callers confirms. |
| test_validate_fails_on_a_bad_line_naming_the_setting | `make validate` catches a bad line | keep | Only test of the python hook (`sdlc check`). |
| test_the_skills_template_and_verifier_run_the_local_check | prompts name `make local-check` | unsure | The first part (target exists, prompts name it) is wiring (keep). The loop of "old instructions must not appear" is wording in six prompts; settle it by checking whether tests/test_rules_index.py or the rule marker for `build.coverage` already holds the rule, then drop the loop. |

Savings if every recommendation here is taken: ~0.05 s (basis: file takes 0.5 s in total and nearly all is script runs that the table keeps).

## tests/scripts/test_delivery_check.py
What it covers: the build-stage `clause-check.sh` (delivery gaps, #106, #257, #374), the approval-quote check (PR #109 review), and the shell `check` commands of two eval tasks. Time: 9.9 s. Tests: 12 functions, 21 cases.

Cost note: `eval_check` and two other tests `shutil.copytree` the whole repo (4.4 MB of tests, no `.git`), run `init_repo` and make a commit, for every test or case: 9 times. `clause-check.sh` only needs `.sdlc/`, `evals/` and `scripts/`. Copy those three folders once per module (the eval checks only rewrite `report.md` and the fake `claude`).

| test | what it protects | verdict | why |
|---|---|---|---|
| test_delivery_check_reads_the_code_with_a_larger_model | one call, sonnet model, allowed tools, row output (#257) | keep | Only test of the build stage's call shape. |
| test_delivery_check_names_the_branchs_changed_files | changed_files list includes untracked, excludes changes/ | cheapen | Right; copies the whole repo. Copy only `.sdlc`, `evals` and `scripts`; saves ~0.8 s. |
| test_delivery_check_runs_when_the_branch_changes_only_its_change_folder | `grep -v` under pipefail (#133) | cheapen | Bug regression for #133, same repo copy. Share one copied work tree with the test above (module fixture, new branch per test); saves ~0.6 s. |
| test_delivery_prompt_example_is_not_an_answer | prompt has no line that starts with `CLAUSES: ` | keep | A token the parser reads (wiring). The `"main verb or noun"` assert is prose; drop it if trimming. |
| test_clause_check_reports_unreadable_requirement_lines_as_unchecked | unreadable requirement becomes an "unchecked" entry | keep | Only test of that path. |
| test_clause_check_reports_unreadable_criteria_as_unchecked | unreadable criterion becomes "unchecked" (#374) | keep | Bug regression for #374. |
| test_delivery_check_keeps_an_approval_only_if_its_quote_is_there (6 cases) | made-up approval quotes are rejected (PR #109 review) | cheapen | Bug regression, keep every input. Six runs of the script (2.78 s) can be one run with six clauses in one answer, asserting on each entry; saves ~2.3 s. Give each clause a distinct text if the script matches by it. |
| test_review_skips_the_clause_check_quietly_without_a_clauses_target | review workflow probes `make -n clauses` | keep | Wiring; only test. |
| test_release_notes_give_the_clauses_recipe_the_makefile_uses | v0.9.0 notes text matches the recipe; STAGE optional | cut | Pins a released, frozen note. tests/test_scenario.py lines 1146 and 1205 run `make clauses CHANGE=0001` without STAGE, which is the real behaviour the comment says it protects. |
| test_approved_gap_eval_reads_the_heading_not_the_phrase (4 cases) | the eval's shell check for an approved gap | cheapen | Right; one full repo copy per case (~0.5 s each). Module-scoped minimal copy; saves ~1.4 s. |
| test_approved_gap_eval_shows_the_script_output_when_it_fails | check prints the script output on failure | cheapen | Same copy cost (0.9 s); saves ~0.7 s. |
| test_unapproved_gap_eval_needs_the_heading (2 cases) | the other eval's check | cheapen | Same copy cost (1.2 s); saves ~0.9 s. |

Savings if every recommendation here is taken: ~6.5 s (basis: 2.3 s from merging the six approval runs, about 3 s from replacing nine repo copies and commits with one minimal module-scoped copy, plus the cut test at ~0).

# Audit E: tests/scripts (part 2, 34 files)

Notes that apply to many files below.
- Rule holders in this group (rules.md `test:` entries): `routing.change-from-branch` is held by `test_current_change.py::test_the_branch_names_the_change`. `review.earlier-notes` is held by `test_review_earlier_summary.py::test_the_review_reads_the_earlier_summary_with_mains_copy`. Nothing in `tests/test_rules_index.py` points at any other test in these files.
- `make check` already runs `exec-bits` (every `*.sh` tracked in git must be 100755, `.sdlc/sdlc.mk` line 53). So every "the script is executable in git" test on a `.sh` file duplicates it. I mark those cut. The one on `tidy-worktrees.py` is not a `.sh`, so it stays.
- Several scripts here are only called by a workflow that passes fixed, well-formed arguments (`review-started.sh`, `review-earlier-summary.sh`, `review-threads.sh`, `ci-change-thread.sh`, `overlay-changes.sh`, `check-trial-sha.sh`; I grepped `.github/workflows`). Their usage-error tests check inputs the caller cannot send. Each costs about 0.01 s, so cutting them saves noise, not time.
- Times for `test_stack_needs`, `test_ci_concurrency`, `test_review_skills`, `test_mention_workflow`, `test_sdlc_skill_sync`, `test_scripts_parse`, `test_agents` are not in file-times.txt or times.json (below the report threshold). I treat them as about 0.0 s.
- The main time is in a handful of waits and repo setups: three 2 s waits in `test_review_started.py` (about 6.4 s), seven `make clauses` runs in one test in `test_clause_check.py` (2.7 s), and seven repo copies in `test_eval_runner.py`.

## tests/scripts/test_review_started.py
What it covers: review-started.sh, which marks the PR when GitHub blocked the Claude review (#352), plus the workflow that runs it. Time: 6.6 s. Tests: 11 functions, 13 cases.

| test | what it protects | verdict | why |
|---|---|---|---|
| test_a_blocked_review_is_reported_on_the_pr | A startup_failure run sets claude-review to failure with the link, and the job goes red (#352) | keep | Bug regression (#352); the only test of the main path. |
| test_a_review_that_started_is_left_to_report_for_itself (3 cases) | A success, in_progress or cancelled run is left alone | keep | Only test of the not-blocked path. The three states take the same branch (state != startup_failure), but the cases cost 0.02 s each. |
| test_it_waits_for_the_run_to_appear | Polling finds a run that shows up on the third look | cheapen | Takes 2.1 s because SDLC_REVIEW_START_WAIT=2 and POLL=1 force real sleeps. Use WAIT=1 and `gh([], [run])` (one empty look, then the run): about 1 s. Poll is an integer in `((waited += poll))`, so it cannot be fractional. |
| test_no_run_within_the_wait_says_nothing | With no run, the script gives up and says so | cheapen | 2.2 s waiting for nothing. With SDLC_REVIEW_START_WAIT=0 the loop makes one look and exits (`waited -lt wait` is false at once): about 0.03 s. |
| test_an_old_blocked_run_doesnt_count | A startup_failure run from before this event is ignored | cheapen | 2.1 s for the same reason. WAIT=0 gives the same result in about 0.03 s. |
| test_the_newest_run_decides | Of several runs the newest decides | keep | Only test of ordering; 0.02 s. |
| test_a_newer_review_status_is_left_alone | A later claude-review status is not overwritten | keep | Only test of that guard; cheap. |
| test_an_older_review_status_is_replaced | An earlier status is replaced by the failure | merge | Same setup as test_a_blocked_review_is_reported_on_the_pr with one older status added; fold in as a second assertion. Saves one fixture, about 0.03 s. |
| test_it_looks_only_at_the_reviews_runs_on_this_head | The API call names the review workflow, head sha and event | merge | Same setup as test_a_blocked_review_is_reported_on_the_pr; assert the call there. |
| test_usage_errors | A non-numeric PR or a short sha exits 2 | cut | Only caller is sdlc-review-started.yml, which passes `"$PR" "$HEAD_SHA"` from the event. It cannot send either input. |
| test_the_workflow_follows_the_reviews_events_on_public_repos_only | The started-workflow's events match the review workflow's, and runs on public same-repo PRs only | merge | The first two asserts (the `types:` line and the `reopened` guard) repeat test_bootstrap.py::test_review_runs_on_every_push_only_with_auto_merge. Keep the started-workflow asserts, drop the repeats. |

Savings if every recommendation here is taken: ~5.4 s (basis: three waits of 2.1 to 2.2 s become about 0.03, 0.03 and 1.0 s, per times.json; the merges add about 0.1 s).

## tests/scripts/test_current_change.py
What it covers: current-change.sh, which says which change a copy of the code is for (from the branch, the folder name or SDLC_CHANGE). Time: 1.3 s. Tests: 11 functions, 26 cases.

| test | what it protects | verdict | why |
|---|---|---|---|
| test_the_branch_names_the_change (3 cases) | A build/plan/fix branch names its change, also from a subfolder | keep | Rule holder: `routing.change-from-branch`. |
| test_no_change (3 cases) | main, chore/bump and a branch for a change that doesn't exist give no change | keep | Only test of the empty result; cheap. |
| test_the_folder_names_the_change_when_the_branch_does_not (5 cases) | A worktree folder named 0003 or 0003-x names the change | keep | Only test of the folder rule. |
| test_the_branch_beats_the_folder | Branch wins over folder | keep | Only test of that precedence. |
| test_the_branch_beats_sdlc_change | Branch wins over SDLC_CHANGE | keep | Bug regression (#395). |
| test_sdlc_change_names_the_change_when_the_copy_does_not (3 cases) | SDLC_CHANGE is used when branch and folder say nothing | keep | Only test of that fallback. |
| test_sdlc_change_that_is_no_change_is_ignored | A milestone or unknown SDLC_CHANGE is ignored | keep | Bug regression (#395). |
| test_a_milestone_branch_names_its_change (2 cases) | build/0003-x-m7 and -m12 name 0003-x | merge | Add the two names to the branch-case list in test_the_branch_names_the_change (the rule holder). Same assertion. |
| test_a_milestone_folder_names_its_change (3 cases) | Folder 0003-m7 and 0003-x-m7 name the change | merge | Add to the cases of test_the_folder_names_the_change_when_the_branch_does_not. Same assertion. |
| test_only_an_m_and_a_number_end_a_milestone_branch (3 cases) | build/0003-x-m, -mx and -7 are not milestone branches | keep | Only test of the milestone regex's edges (#395); each case is 0.04 s. |
| test_outside_a_repo | No repo gives no change | keep | Only test of that path; a user hits it in a plain folder. |

Cheaper setup: every case builds its own repo (init, commit). Make the `repo` fixture module-scoped and have the branch cases switch branches in it. That would save about 0.4 s of the 1.3 s. The worktree cases need their own folders but can still share the one repo.

Savings if every recommendation here is taken: ~0.4 s (basis: about 26 repo setups at 0.04 s each, half of them avoidable).

## tests/scripts/test_clause_check.py
What it covers: clause-check.sh with a fake `claude`: one model call per change, how the answer is read, unchecked results, usage, and the review workflow's clause-check step. Time: 5.1 s. Tests: 11 functions, 23 cases.

| test | what it protects | verdict | why |
|---|---|---|---|
| test_clause_check_makes_one_small_model_call_for_the_whole_change | One haiku call for all requirements | keep | Bug regression (#257). |
| test_clause_check_reads_a_requirement_the_answer_leaves_out_as_unchecked | A requirement missing from the answer is unchecked, an unsent one is dropped | keep | Only test of the left-out and extra-requirement paths. |
| test_clause_check_reports_nothing_when_every_clause_is_covered | Fully covered gives an empty list | keep | Only test of the clean result that CI sees. |
| test_clause_check_fails_safe_on_an_answer_it_cant_read (7 cases) | Any unreadable answer, or a failed call, gives unchecked entries and exit 0 | cheapen | 2.74 s, 0.39 s a case, because each case runs `make clauses`. The cases are conjuncts of one jq expression. Keep: no CLAUSES line, not JSON, old shape, no clauses list, call failed (5). Cut "not a list" and "clauses not objects" (2). Saves about 0.8 s. |
| test_clause_check_reads_as_covered_only_what_the_answer_names | `CLAUSES: []` (the old shape) reads as unchecked | merge | Same outcome as test_clause_check_reads_a_requirement_the_answer_leaves_out_as_unchecked (an answer that names nothing). Add it as a second call there. Saves about 0.3 s. |
| test_clause_check_takes_the_last_clauses_line_and_a_single_missing_value | The last CLAUSES line wins; a string `missing` becomes a list | keep | Only test of both behaviours. |
| test_clause_check_makes_no_call_when_no_requirement_changed | An unchanged spec makes no model call | keep | Only test of the no-cost path. |
| test_clause_check_dry_run_reads_as_unchecked | The echo adapter's example answer is not read as real | keep | Guards a prompt/script token contract. |
| test_clause_check_usage (7 cases) | Bad arguments exit 2 with usage | keep | A person can run clause-check.sh by hand and CI passes a mode flag; no `make` run, 0.02 s total. |
| test_clause_check_fails_when_the_spec_cant_be_split | A missing spec.md fails with a clear message | keep | Only test of that error path. |
| test_review_runs_the_clause_check_before_the_review_and_never_fails_on_it | The review workflow's step order, its overlay copy, no `claude -p` | unsure | Many asserts on workflow text. The `claude -p` part repeats the stack/adapter rule. Settle by deciding if step order and strings are worth a test or a workflow lint; about 0 s either way. |

Savings if every recommendation here is taken: ~1.1 s (basis: two cases at 0.39 s plus one test at 0.30 s, from times.json).

## tests/scripts/test_review_event_policy.py
What it covers: review-event-policy.sh, which checks and creates the Actions event policy a public repo needs (#352). Time: 0.5 s. Tests: 10 functions, 18 cases.

| test | what it protects | verdict | why |
|---|---|---|---|
| test_a_private_repo_needs_no_policy | Private repos pass | keep | Only test of that path (#352). |
| test_a_public_repo_without_a_policy_is_blocked | Public repo with no policy fails | keep | Only test of the blocked result (#352). |
| test_the_scoped_policy_lets_the_review_through | The narrow policy passes | keep | Only test of the pass result; also shown by test_create_posts_the_narrowest_policy, but cheap. |
| test_which_policies_count (7 cases) | Which policy shapes allow pull_request_target | keep | Only test of the matching rules; 0.23 s total. |
| test_one_covering_policy_that_leaves_the_event_out_blocks_it | A second policy that leaves the event out blocks it | keep | Only test of the allowlist-intersection rule. |
| test_other_kinds_of_rule_dont_count | A non-event rule is ignored | keep | Only test of that filter. |
| test_what_it_cant_read_is_not_checked (3 cases) | Unreadable data gives exit 2 | keep | Real case: no admin rights. |
| test_create_posts_the_narrowest_policy | create posts the policy that check accepts | keep | Only test of create. |
| test_the_review_workflow_uses_only_the_event_the_policy_allows | The review workflow has no second trigger | keep | CI-facing wiring: a second trigger would be blocked. |
| test_usage_errors | No args or only `check` exit 2 | keep | A person runs this by hand; 0.01 s. |

Savings if every recommendation here is taken: ~0 s (basis: the whole file is 0.5 s and every row is the only test of its path).

## tests/scripts/test_main_docs_only.py
What it covers: main-docs-only.sh and the CI job that picks `make validate` or `make check FULL=1` on a push to main (#240). Time: 1.0 s. Tests: 10 functions, 25 cases.

| test | what it protects | verdict | why |
|---|---|---|---|
| test_a_docs_only_push_says_validate_is_enough (4 cases) | docs, changes/, top-level md and docs assets count as docs | keep | Only test of the docs path (#240). |
| test_any_other_file_runs_everything (5 cases) | code, nested md, workflows, skills, Makefile run everything | keep | Only test of the code path. |
| test_when_unsure_it_runs_everything (4 cases) | Bad or missing before-sha runs everything | cheapen | "empty" and "garbage" hit the same first check (`^[0-9a-f]{7,40}$`). Drop "garbage". Saves about 0.03 s. |
| test_an_empty_push_runs_everything | before == after runs everything | keep | Only test of that branch. |
| test_a_squash_and_a_merge_commit_are_judged_alike | A merge commit is judged by its diff | cut | The script only runs `git diff --name-only before after`; there is no log or first-parent code to differ. test_a_docs_only_push_says_validate_is_enough already covers the diff. About 0.06 s. |
| test_the_script_arrives_executable | 100755 in git | cut | `make exec-bits` (in `make check`) already fails any `*.sh` that is not 100755. |
| test_main_runs_validate_only_for_a_docs_only_push_when_opted_in (6 cases) | The CI job picks validate or full by file kind and by SDLC_MAIN_DOCS_SKIP | keep | Only test of the CI job end to end (#240). |
| test_the_which_step_says_why_it_chose | The step's output names the reason | keep | Only test of the printed reason; cheap. |
| test_each_mode_has_its_own_named_step_for_the_jobs_api | Step names are a contract with release gates | keep | Documented contract (spellbound3d release-gate, #240). |
| test_the_which_step_reads_the_variable_and_commits_through_env_only | No `${{` in the script, inputs via env | keep | Injection guard on the CI job. |

Savings if every recommendation here is taken: ~0.1 s (basis: two small cuts and one case at 0.03 to 0.08 s each).

## tests/scripts/test_docs_only_check.py
What it covers: scripts/docs-only.sh and how `make check-test` / `make test` use it, plus workflow wiring for FULL=1. Time: 1.6 s. Tests: 10 functions, 25 cases.

| test | what it protects | verdict | why |
|---|---|---|---|
| test_docs_only_branch_is_recognised (4 cases) | Docs-only branches are detected | keep | Only test of the docs path (#140). |
| test_any_other_change_runs_the_tests (11 cases) | Each non-doc path kind makes the suite run | cheapen | 0.51 s for 11 repos. Build one repo and commit each path in turn (reset between), or cut to one case per distinct script branch (release-notes, other docs dir, nested path, top-level non-md). Saves about 0.3 s. |
| test_uncommitted_and_untracked_changes_count | A local `make check` sees uncommitted files | keep | Only test of that path. |
| test_when_unsure_everything_runs | Missing base, no merge base, nothing changed | keep | Only test of the fall-back paths. |
| test_make_check_test_skips_the_suite_for_docs_only | check-test skips pytest for docs | keep | Only test of the make wiring (0.09 s). |
| test_make_check_test_runs_the_suite_for_code_or_full | FULL=1 and tests-only runs | merge | The last `make check-test FULL=1` repeats the first one. Drop it. The tests-only part overlaps test_scenario_needed.py::test_docs_and_other_tests_leave_them_out at the script level but adds the make line, so keep that part. |
| test_make_check_test_runs_the_scenario_tests_for_what_they_test (3 cases, 0.32 s) | check-test runs all tests when scenario files change | merge | Same rule as test_scenario_needed.py::test_anything_they_test_runs_them (14 cases) one level lower. Keep one case here for the make line, cut two. Saves about 0.2 s. |
| test_make_test_runs_everything | `make test` runs everything | keep | Only test of that target. |
| test_the_scenario_tests_are_marked_and_main_and_the_release_run_them | pytestmark, marker, release runs FULL=1 | merge | The release assertion repeats the one in the test below. Merge the two into one test. |
| test_check_runs_the_tests_through_check_test_and_main_runs_them_all | Makefile `check:` line, CI runs FULL=1 | merge | See above. |

Savings if every recommendation here is taken: ~0.5 s (basis: 0.3 s from the 11-case loop plus 0.2 s from two scenario cases, per times.json).

## tests/scripts/test_review_earlier_summary.py
What it covers: review-earlier-summary.sh (the summary a re-review replaces, and the PR's commits) and the workflow step that runs it. Time: 0.3 s. Tests: 9 functions, 13 cases.

| test | what it protects | verdict | why |
|---|---|---|---|
| test_it_prints_the_newest_bot_summary_and_the_commits | Newest bot summary and the commit list printed | keep | Only test of the main output (#242). |
| test_a_person_quoting_the_count_line_is_not_the_summary | A person's comment is not the summary | keep | Security-shaped guard (#242). |
| test_a_bot_comment_without_the_count_line_is_not_the_summary | A bot comment without the hidden line is not the summary | keep | Only test of that filter. |
| test_a_pr_with_no_comments_or_commits_is_a_first_review | Empty PR reads as a first review | keep | Only test of the first-review text. |
| test_unreadable_github_fails_closed_with_nothing_on_stdout | A GitHub error gives exit 3 and empty stdout | keep | Only test of fail-closed (#242). |
| test_bad_arguments_print_usage (3 cases) | Empty, injected or word PR number exits 2 | cut | Only caller is sdlc-claude-review.yml with `"$PR"` from the event, always a number. 0.02 s. |
| test_the_script_arrives_executable | 100755 in git | cut | Covered by `make exec-bits`. |
| test_the_review_reads_the_earlier_summary_with_mains_copy | The workflow step uses main's script, writes the file, and both prompts read it | keep | Rule holder: `review.earlier-notes`. |
| test_the_review_is_told_whether_to_create_or_edit_its_summary (3 cases) | The workflow step sets `edit=` correctly for first, repeat and unreadable | keep | Bug regression (#266); runs the real step. |

Savings if every recommendation here is taken: ~0.05 s (basis: the file is 0.3 s in total).

## tests/scripts/test_prompt_budget.py
What it covers: scripts/prompt-budget.sh, the word budget for each prompt (#201). Time: 0.6 s. Tests: 9 functions, 11 cases.

| test | what it protects | verdict | why |
|---|---|---|---|
| test_every_prompt_within_budget_is_ok | Within budget prints ok and word count | keep | Only test of the clean output. |
| test_a_prompt_over_budget_warns_but_passes | Over budget warns, exit 0 | keep | Only test of the warning (#201). |
| test_strict_mode_fails_on_a_warning | PROMPT_BUDGET_STRICT=1 turns a warning into a failure | keep | Only test of strict mode. |
| test_rule_markers_do_not_count | `<!-- rule: id -->` markers are not words | keep | Tied to the rules index (#201). |
| test_a_prompt_with_no_budget_warns | A new prompt without a row warns | keep | Only test of that warning. |
| test_a_stale_or_broken_budget_row_fails (3 cases) | Missing file, non-number, missing value fail | keep | The budget file is hand-edited; each row is a distinct message. |
| test_a_missing_budget_file_fails | No budget file exits 1 | keep | Only test of that error. |
| test_the_framework_has_a_budget_for_every_prompt | The real prompt tree has a row for each | keep | Only test that enforces a row for a new prompt. Runs on the real tree, 0.18 s. |
| test_make_check_runs_the_budget | `make check` includes prompt-budget | unsure | A text check on the Makefile. Settle by deciding if `make check`'s own run of prompt-budget makes it redundant. |

Savings if every recommendation here is taken: ~0 s.

## tests/scripts/test_review_silent_retry.py
What it covers: review-denials.sh, and the review workflow's "post nothing, run once more" steps (#157). Time: 0.1 s. Tests: 8 functions, 11 cases.

| test | what it protects | verdict | why |
|---|---|---|---|
| test_review_denials_lists_each_refused_call | Refused tool calls are listed, long input cut | keep | Bug regression (#157). |
| test_review_denials_lists_each_tool_call_with_calls | `--calls` lists tool calls, never text or results | keep | Only test of `--calls`, and of the no-leak rule. |
| test_review_denials_reads_a_single_result_object | A lone result object is read | unsure | Does claude-code-action ever write a bare object? The step's input is its execution file. Settle by checking an action output; costs 0.01 s. |
| test_review_denials_never_fails (4 cases) | Missing, empty, bad JSON, no result: exit 0 with a message | keep | Real cases when the action dies early; the step must not hide the first failure (#157). |
| test_the_review_runs_once_more_when_it_posts_nothing | Workflow step order, the retry's inputs equal the first review's, artifact upload | keep | Bug regression (#157); the only test that the retry is identical to the first run. |
| test_every_command_the_review_is_told_to_run_is_allowed | Every `gh` command in the prompt is on the allowlist | keep | Bug regression (#157, spellbound3d#287). |
| test_a_first_review_that_posts_nothing_is_a_warning_on_the_run | Warning shown when the first review posts nothing | keep | Bug regression (#157); runs the real step. |
| test_a_first_review_that_posted_has_no_warning | No warning when it posted | merge | Same helper and step as the test above with posted=0; fold it in as a second call. About 0.01 s. |

Savings if every recommendation here is taken: ~0 s (basis: the file totals 0.1 s).

## tests/scripts/test_tidy_worktrees.py
What it covers: tidy-worktrees.py, which removes a worktree only when its PR is merged and its work is saved (#279). Time: 1.3 s. Tests: 7 functions, 11 cases.

| test | what it protects | verdict | why |
|---|---|---|---|
| test_a_finished_copy_is_listed_then_removed_with_go_and_its_own_files_saved | Listing removes nothing, --go removes and saves ignored files | keep | Only test of removal; data safety (#279). |
| test_a_copy_whose_work_isnt_finished_stays (5 cases) | No PR, open PR, dirty, unpushed, other commit all keep the copy | cheapen | 0.56 s: each case clones a seed, a bare origin and a main (about 0.11 s). Build one repo with five copies in a single test. Saves about 0.4 s. |
| test_a_copy_a_process_works_in_stays | A copy with a process in it stays | keep | Data safety. It has a 0.2 s sleep and a 30 s child: replace the sleep with a poll for the process's cwd to save about 0.15 s. |
| test_the_main_checkout_always_stays | main is never removed | merge | Add one line to test_a_finished_copy_is_listed_then_removed (the listing already has main). Saves one clone, about 0.08 s. |
| test_bad_arguments_print_the_usage | `--force` exits 2 | keep | A person runs this by hand. |
| test_it_is_synced_and_executable | 100755 in git | keep | A `.py`, so `make exec-bits` (`*.sh`) does not cover it. |
| test_without_proc_it_asks_lsof_which_folders_processes_run_in | The macOS fallback through lsof | unsure | Linux CI never has a missing /proc; this is for a macOS user. Settle by asking whether anyone runs it on macOS. 0.08 s. |

Savings if every recommendation here is taken: ~0.6 s (basis: 0.4 s from sharing a repo, 0.15 s from the sleep, 0.08 s from the merge).

## tests/scripts/test_runner_requirements.py
What it covers: `.sdlc/runner-requirements.txt`: record format, hashes, and that every program the synced CI paths call is listed (#232). Time: 0.1 s. Tests: 7 functions, 11 cases.

| test | what it protects | verdict | why |
|---|---|---|---|
| test_it_is_synced | The file is in the sync manifest | keep | Only test of that. |
| test_every_line_is_a_known_record_with_its_fields | The file's format matches what the bake reads | keep | Contract with aws-build-runner (#232). |
| test_each_exact_tool_has_one_hash_for_its_version_and_its_minimum_is_below_it | One sha256 per exact tool; minimum at or below version | keep | Same contract. |
| test_the_claude_code_version_it_names_is_the_one_install_claude_pins | The version in the file matches install-claude.sh | keep | Version-drift guard. |
| test_every_program_the_ci_paths_call_is_listed | No unlisted program in CI shell | keep | The test's reason for existing (#232). |
| test_the_scan_sees_the_programs_it_is_meant_to (5 cases) | The scanner finds gh, jq, node, secret-tool, claude | cheapen | Each case re-scans every workflow and script. Compute `called` once (a module-level cache) and loop in one test. Saves about 0.05 s. |
| test_the_listed_tools_are_used | Every listed tool is called somewhere | keep | Stops dead entries. |

Savings if every recommendation here is taken: ~0.05 s.

## tests/scripts/test_review_threads.py
What it covers: review-threads.sh, which turns PR review threads into JSON for the review, and a workflow check. Time: 0.1 s. Tests: 7 functions, 7 cases.

| test | what it protects | verdict | why |
|---|---|---|---|
| test_each_thread_says_whether_it_is_resolved_and_who_wrote_what | Thread JSON shape | keep | Only test of the main output. |
| test_no_threads_is_an_empty_list | No threads gives `[]` | keep | Only test of the empty case. |
| test_long_bodies_are_cut | Bodies are cut at 600 characters | keep | Only test of the cut. |
| test_unreadable_threads_fail_closed_with_nothing_on_stdout | Unreadable gives exit 3 and empty stdout | keep | Fail-closed guard. |
| test_bad_arguments_print_usage | A non-number PR exits 2 | cut | Only caller is sdlc-claude-review.yml with a PR number. |
| test_the_review_reads_thread_state_from_the_file_not_the_api | Workflow uses the file, no `gh api graphql` in the allowlist | keep | Wiring: the review reads a file a script wrote. |
| test_each_thread_says_who_resolved_it_a_person_or_a_bot | Resolver identity and thread id | keep | Bug regression (#365). |

Savings if every recommendation here is taken: ~0 s.

## tests/scripts/test_fast_path_title.py
What it covers: check-pr-title.sh on fast-path bug PRs, and the skill and docs text that name the fast path (#154, #160, #366). Time: 1.7 s. Tests: 7 functions, 20 cases.

| test | what it protects | verdict | why |
|---|---|---|---|
| test_pr_title_lets_a_fast_path_bug_be_a_fix (12 cases) | Which title and file lists count as a fast-path fix | keep | Only test of the title rule for the fast path; 1.05 s (0.09 s a case, one subprocess each). |
| test_pr_title_suggests_fix_for_a_fast_path_pr (3 cases) | The error text suggests `fix(<slug>)` | merge | Case "fix: no scope" repeats a case above. Fold the message check into the first test's cases. Saves about 0.15 s. |
| test_sdlc_pr_runs_both_walkthroughs_on_a_fast_path_pr | The pr skill's `fix(<slug>)` row names both walkthroughs in order | cut | Asserts the wording of a prompt (rules.md row `pr.fast-path-both` has no holder; CLAUDE.md says to test a rule through its marker and holder, never by wording). Issue #154 is cited, but it is a feature. |
| test_review_rules_name_the_failing_test_commit_the_lock_reads | A phrase in REVIEW.md and `test(` in tests-locked.sh | cut | Pure wording. `build.failing-test-locked` is held by tests-locked.sh and tests/scripts/test_tests_locked.py. |
| test_intent_offers_the_fast_path_unless_the_repo_turns_it_off | Intent skill and settings.md name `Bug path: full` | unsure | Prompt wording, but #160 is cited and the row `intent.bug-path` is held by evals, not a test. Settle by confirming those evals cover it. |
| test_build_has_the_fast_path_section_intent_and_its_anchor_name | Build skill heading and anchor link text | unsure | A link-anchor check is wiring, but it asserts a heading string. Settle by checking whether a link checker covers anchors. |
| test_a_long_file_list_passes_every_time | `grep -q` under pipefail no longer SIGPIPEs on long file lists | cheapen | Bug regression (#366), so keep it, but 0.45 s: 30000 names is about 1.6 MB. A pipe buffer is 64 KB, so 6000 names (about 330 KB) is still five times over it. Saves about 0.3 s. |

Savings if every recommendation here is taken: ~0.45 s (basis: 0.3 s from the long list, 0.15 s from the merge; the cuts are 0 s).

## tests/scripts/test_ci_change_thread.py
What it covers: ci-change-thread.sh, which posts one approval thread when a PR changes CI files (ADR 0001, #293). Time: 0.9 s. Tests: 7 functions, 7 cases.

| test | what it protects | verdict | why |
|---|---|---|---|
| test_no_ci_change_posts_nothing | No approval-list files posts nothing | keep | Only test of the quiet path. |
| test_a_ci_change_gets_one_thread_listing_its_files | One thread lists the files | keep | Only test of the main path (rule `review.ci-change-thread` area). |
| test_the_same_change_isnt_asked_twice_but_a_new_one_is | Dedup by the job's own marker, new change asks again | keep | Only test of dedup, and of the "someone quoting the marker" guard. |
| test_it_tries_the_next_file_and_fails_when_none_takes_it | Falls back to the next file, fails when none works | keep | Only test of that fallback (a path GitHub refuses). |
| test_it_fails_closed_when_the_comments_cant_be_read | Unreadable comments fail, nothing posted | keep | Fail-closed guard. |
| test_usage | Missing arg or a non-number PR exits 2 | cut | Only caller is the review workflow with `$PR`, `main`, `$HEAD_SHA`. |
| test_its_thread_is_the_one_descopes_decided_reads | The lead-in and bot name match between two scripts; synced; executable | cheapen | Keep the two string cross-checks (PR #307) and the synced check. Drop the `ls-files` exec-bit call (a subprocess, covered by `make exec-bits`). |

Cheaper setup: each test builds a git repo (0.1 to 0.16 s). The tests that only differ by files could share it. Little to save.

Savings if every recommendation here is taken: ~0.05 s.

## tests/scripts/test_spec_pr.py
What it covers: spec-pr.sh, which opens one spec PR per accepted change (pending and open modes). Time: 1.1 s. Tests: 6 functions, 6 cases.

| test | what it protects | verdict | why |
|---|---|---|---|
| test_spec_pr_pending_skips_changes_with_an_open_spec_pr | Changes with an open spec PR are skipped | keep | Only test of the pending filter. |
| test_spec_pr_pending_fails_when_github_errors | A GitHub error fails rather than opening a duplicate | keep | Duplicate-PR guard. |
| test_spec_pr_open_pushes_one_branch_per_change_named_after_it | One branch and PR per change, stray files not pushed | keep | Only test of open. |
| test_spec_pr_open_closes_an_older_run_numbered_pr_it_supersedes | An old run-numbered PR is closed | keep | Only test of that migration step. |
| test_spec_from_intent_queues_runs_and_uses_spec_pr | The workflow queues runs and calls spec-pr | keep | Wiring (no `GITHUB_RUN_ID` in the workflow). |
| test_spec_pr_pending_skips_a_withdrawn_change | Withdrawn changes get no spec | keep | Bug regression (#286). |

Cheaper setup: `spec_repo` builds a bare remote, a repo and a fake gh for each test. Only the open tests need the remote. Savings small.

Savings if every recommendation here is taken: ~0.1 s.

## tests/scripts/test_overlay_changes.py
What it covers: overlay-changes.sh, which copies main and puts the PR's changed change folders in as data (ADR 0001, #293). Time: 0.3 s. Tests: 6 functions, 6 cases.

| test | what it protects | verdict | why |
|---|---|---|---|
| test_puts_the_prs_changed_folders_into_a_copy_of_main | Main's Makefile stays; changed folders overlaid | keep | Only test of the main path; security (the PR's code never runs). |
| test_a_folder_the_pr_trims_loses_its_files | A deleted plan is gone from the copy | keep | Only test of deletion. |
| test_symlinks_and_submodule_links_are_left_out | Symlinks to files outside are not copied | keep | Security guard (the link could read `/proc/self/environ`). |
| test_no_spec_or_plan_changed_makes_nothing | No spec or plan changed makes no copy | keep | Only test of the empty case. |
| test_bad_usage_and_unknown_commits | Too few arguments exits 2, a bad commit exits 3 | cut | Only caller is the review workflow, which passes `"$copy" HEAD "$HEAD_SHA"`. |
| test_it_is_synced_and_executable | In the sync manifest; 100755 | cheapen | Keep `synced`; drop the exec-bit subprocess (`make exec-bits`). |

Savings if every recommendation here is taken: ~0.05 s.

## tests/scripts/test_install_claude.py
What it covers: install-claude.sh (a pinned, job-local Claude Code install) and a scan of workflows for global installs (#136). Time: 0.1 s. Tests: 6 functions, 24 cases.

| test | what it protects | verdict | why |
|---|---|---|---|
| test_install_claude_installs_into_the_job_temp_folder | Pinned, local install; the runner's home untouched | keep | Bug regression (#136). |
| test_install_claude_takes_the_version_from_the_environment | CLAUDE_CODE_VERSION overrides the pin | keep | Only test of the override. |
| test_install_claude_fails_when_npm_leaves_no_claude | A missing claude fails cleanly | keep | Only test of that error. |
| test_no_workflow_installs_anything_globally (13 cases) | No `npm -g` and no claude-code in any workflow or action | cheapen | One case per file. Loop inside one test: same coverage, no 13 test setups. Saves about 0.03 s. |
| test_the_global_install_check_catches (7 cases) | The regex in this test file catches seven forms | keep | Stops the scan above from passing vacuously; 0 s. |
| test_workflows_that_run_claude_install_it_first | Four workflows call install-claude.sh | keep | Wiring. |

Savings if every recommendation here is taken: ~0.03 s.

## tests/scripts/test_bootstrap.py
What it covers: bootstrap-github.sh help and the text of the review workflow and bootstrap script. Time: 0.0 s. Tests: 6 functions, 6 cases.

| test | what it protects | verdict | why |
|---|---|---|---|
| test_bootstrap_help_and_bad_args | `--help` exits 0, unknown flag exits 2 | merge | test_gitignore_baseline.py::test_bootstrap_help_lists_every_step runs the same `--help`. Merge the two into one test: one call fewer. |
| test_bootstrap_creates_the_review_label_the_workflow_listens_for | Script creates the `review` label the workflow reads | keep | Wiring: a token written by one file and read by another. |
| test_review_runs_on_every_push_only_with_auto_merge | The review workflow's events and the auto-merge guard | keep | Bug regression (#89, #11). It owns the `types:` assertions; test_review_started.py repeats two of them. |
| test_review_runs_once_per_pr_at_a_time | Job-level concurrency group, cancel-in-progress | keep | Only test of that. |
| test_review_clears_its_label_through_the_rest_api | No `gh pr edit`, uses the REST DELETE | keep | Guards the Projects (classic) GraphQL failure. |
| test_bootstrap_adds_the_review_event_policy_through_the_shared_script | Step 10 uses review-event-policy.sh and respects dry-run | unsure | Asserts strings in a bash script (`policy_sh=...`, `((dry))`). Settle by running bootstrap with a fake gh in dry-run and checking its output. |

Savings if every recommendation here is taken: ~0 s.

## tests/scripts/test_scenario_needed.py
What it covers: scripts/scenario-needed.sh, which decides if a PR runs the slow scenario tests. Time: 0.8 s. Tests: 5 functions, 21 cases.

| test | what it protects | verdict | why |
|---|---|---|---|
| test_docs_and_other_tests_leave_them_out (4 cases) | Docs and other tests skip the scenario run | keep | Only test of the skip (#208 area). |
| test_anything_they_test_runs_them (14 cases) | Each path kind that scenario tests exercise triggers them | cheapen | 0.57 s: a repo per case. The script has three `case` arms plus two named files. Keep one case per arm (about 5 cases): `.sdlc/scripts/…`, `.github/…`, `tests/test_scenario.py`, `tests/fixtures/…`, top-level `Makefile`. Saves about 0.35 s. |
| test_an_uncommitted_change_counts | Untracked files count | keep | Only test of that path. |
| test_when_unsure_it_runs_them | Missing base or no merge base runs them | keep | Only test of the fall-back. |
| test_the_script_is_executable_in_git | 100755 in git | cut | Covered by `make exec-bits`. |

Savings if every recommendation here is taken: ~0.4 s (basis: nine of the 14 cases at about 0.04 s each, plus one subprocess).

## tests/scripts/test_review_carry_forward.py
What it covers: review-current.sh with a real git repo: a merge of main that adds nothing keeps the review (#182), anything else needs one. Time: 0.9 s. Tests: 5 functions, 6 cases.

| test | what it protects | verdict | why |
|---|---|---|---|
| test_a_merge_of_the_base_with_the_same_diff_keeps_the_review | A clean base merge keeps the review | keep | Bug regression (#182, PR #176). |
| test_a_merge_that_changes_the_prs_diff_still_needs_a_review | A merge with a slipped-in change needs a review | keep | Only test of the security edge of #182. |
| test_a_plain_commit_after_the_review_still_needs_one | A normal commit needs a review | merge | Not a merge commit, so the carry-forward code is not entered. test_review_current.py::test_review_current_marks_commits_after_the_review_as_not_reviewed already covers it with no git repo. |
| test_without_a_readable_base_every_push_needs_a_review (2 cases) | Missing or unknown BASE_REF fails safe | keep | Only test of the fail-safe; the two cases take different branches (unset vs nonexistent ref). |
| test_the_unreviewed_push_job_gives_the_script_the_base_and_history | The workflow passes BASE_REF and fetch-depth 0 | keep | Wiring for #182. |

Cheaper setup: `base_merge` makes a repo with 3 commits and a branch each time (about 0.2 s). A shared repo would need resets. Little to save.

Savings if every recommendation here is taken: ~0.2 s (the merged test).

## tests/scripts/test_stack_needs.py
What it covers: every setup-stack call in a workflow declares SDLC_STACK_NEEDS, and the doc matches (#239). Time: about 0 s. Tests: 4 functions, 6 cases.

| test | what it protects | verdict | why |
|---|---|---|---|
| test_every_setup_stack_call_says_what_its_job_needs | Each call has the right level | keep | Only test of #239's contract. |
| test_each_level_used_is_one_the_doc_defines (3 cases) | The level is documented | merge | test_the_doc_lists_each_job_under_its_level already reads each level's row from the same doc and fails if one is missing. Drop the 3 cases. |
| test_the_doc_lists_each_job_under_its_level | The doc lists jobs by level | keep | Only test of the doc. |
| test_the_doc_says_unknown_means_full | The doc says unset is full | keep | The documented fallback; cheap. |

Savings if every recommendation here is taken: ~0 s.

## tests/scripts/test_next_version.py
What it covers: scripts/next-version.sh: the version bump from commit titles. Time: 0.4 s. Tests: 4 functions, 11 cases.

| test | what it protects | verdict | why |
|---|---|---|---|
| test_first_release_is_0_1_0 | First release is v0.1.0 | keep | Only test of that. |
| test_nothing_to_release | No commits since the tag exits 1 | keep | Only test of that path (it stops an empty release). |
| test_bump_from_titles (8 cases) | fix, feat, breaking and merge-commit bumps | keep | Only test of the release version. The two docs/ci cases and the first fix case take one branch; fine at 0.04 s a case. |
| test_breaking_change_after_1_0_bumps_major | A breaking change after 1.0 bumps major | keep | Only test of the 1.x rule. |

Savings if every recommendation here is taken: ~0 s.

## tests/scripts/test_gitignore_baseline.py
What it covers: bootstrap-github.sh `--gitignore-only`, plus text checks on the bootstrap script. Time: 0.1 s. Tests: 4 functions, 4 cases.

| test | what it protects | verdict | why |
|---|---|---|---|
| test_bootstrap_adds_missing_gitignore_lines_once | Missing baseline lines are added once | keep | Only behaviour test of the gitignore step. |
| test_bootstrap_turns_on_branch_deletion_idempotently | Strings `delete_branch_on_merge` and `strict:` in the script | unsure | Asserts source text of a bash script, not behaviour. Settle by running the step with a fake gh. 0 s. |
| test_bootstrap_can_refresh_the_app_key_secret | Strings `--update-agent-key` in the script | unsure | Same: source text. |
| test_bootstrap_help_lists_every_step | `--help` lists steps 1 to 11 | merge | Same `--help` call as test_bootstrap.py::test_bootstrap_help_and_bad_args. Fold in. |

Savings if every recommendation here is taken: ~0 s.

## tests/scripts/test_ci_concurrency.py
What it covers: workflow concurrency groups and the descope-check job condition, evaluated with a small GitHub expression evaluator (#138, #283). Time: about 0 s. Tests: 4 functions, 23 cases.

| test | what it protects | verdict | why |
|---|---|---|---|
| test_ci_cancels_a_prs_stale_run_but_never_one_on_main | PR runs cancel, main runs never do | keep | Bug regression (#138). |
| test_pr_title_cancels_the_older_check_on_the_same_pr | Title check cancels on the same PR | keep | Same (#138). |
| test_which_events_run_the_descope_check (20 cases) | Which review events run the descope job, same repo or fork | keep | Bug regression (#283); pure Python, so 0 s. |
| test_a_descope_check_is_never_cancelled | cancel-in-progress is false | keep | Bug regression (#283). |

Savings if every recommendation here is taken: ~0 s.

## tests/scripts/test_check_trial_sha.py
What it covers: scripts/check-trial-sha.sh: the release's trial line must name the commit it tags (#200). Time: 0.1 s. Tests: 4 functions, 9 cases.

| test | what it protects | verdict | why |
|---|---|---|---|
| test_a_line_naming_the_released_commit_passes (4 cases) | A trial line with the sha passes | keep | Bug regression (#200). |
| test_a_trial_of_an_older_main_fails_naming_both | An old sha fails and says why | keep | Bug regression (v0.17.1 real case). |
| test_a_line_without_the_commit_fails (3 cases) | No sha, a 6-character sha, a sha inside a word | keep | Only test of the matching rules. |
| test_usage | No arguments exits non-zero | cut | Only caller is release.yml: `check-trial-sha.sh "$SDLC_TRIAL" "$GITHUB_SHA"`. 0.01 s. |

Savings if every recommendation here is taken: ~0 s.

## tests/scripts/test_agent_adapter.py
What it covers: agent.sh with the echo adapter (the CI and evals' only route to a model). Time: 0.0 s. Tests: 4 functions, 4 cases.

| test | what it protects | verdict | why |
|---|---|---|---|
| test_agent_echo_reads_stdin | The echo adapter reads a prompt from stdin | keep | The dry-run route that several tests use. |
| test_agent_echo_reads_prompt_file | It reads a prompt file | keep | Only test of the file form. |
| test_agent_rejects_unknown_adapter | Unknown AGENT exits 2 | keep | Only test of that error; a user sets AGENT by hand. |
| test_agent_requires_a_prompt | No prompt arguments fails | keep | Only test; 0 s. |

Savings if every recommendation here is taken: ~0 s.

## tests/scripts/test_stack_contract.py
What it covers: no hook, script, workflow or eval calls the language toolchain directly, only make targets (#169). Time: 0.0 s. Tests: 3 functions, 18 cases.

| test | what it protects | verdict | why |
|---|---|---|---|
| test_ci_hooks_scripts_and_evals_call_only_make_targets | The stack contract on real files | keep | Named in CLAUDE.md as the stack-contract test. |
| test_the_stack_contract_check_catches_a_direct_call (10 cases) | The regex flags ten direct calls | keep | Stops the contract test passing vacuously; 0 s. |
| test_the_stack_contract_check_allows_make_and_the_frameworks_own_tools (7 cases) | The regex allows make and the framework's tools | keep | Stops false alarms; 0 s. |

Savings if every recommendation here is taken: ~0 s.

## tests/scripts/test_review_skills.py
What it covers: wording checks on the po-review, review-findings and agent-identity skills, and the PR title script. Time: about 0 s. Tests: 3 functions, 4 cases.

| test | what it protects | verdict | why |
|---|---|---|---|
| test_review_skills_sign_replies_and_avoid_graphql_pr_commands (2 cases) | Skills sign replies and never run `gh pr edit/view/checkout` | keep | Guards a real failure (Projects classic GraphQL deprecation). |
| test_review_findings_resolves_threads_and_checks_for_bot_commits | The wording of the skills' rules 3 and 4 | cut | A wording check on prompts, against CLAUDE.md's rule that a text check on a prompt is for wiring. The `agent-identity` rules have rule markers in rules.md. |
| test_pr_title_accepts_bug_artifact_prs | the title types intent, bug, spec and plan in check-pr-title.sh; the workflow calls it | merge | The script half is shown by test_fast_path_title.py::test_pr_title_lets_a_fast_path_bug_be_a_fix (a `bug(0010-z)` case passes). Keep the workflow-calls-the-script half and move it there. |

Savings if every recommendation here is taken: ~0 s.

## tests/scripts/test_mention_workflow.py
What it covers: the @claude mention workflow's job condition and its fork-PR safety (#306). Time: about 0 s. Tests: 3 functions, 11 cases.

| test | what it protects | verdict | why |
|---|---|---|---|
| test_which_comments_start_the_mention_job (9 cases) | Who and what starts the job, and never a fork's review comment | keep | Bug regression (#306). |
| test_the_action_refuses_a_forks_pr_itself | `allow_fork_prs` is explicitly false | keep | Bug regression (#306). |
| test_the_job_checks_out_nothing_but_the_events_own_ref | One checkout with no ref | keep | Bug regression (#306). |

Savings if every recommendation here is taken: ~0 s.

## tests/scripts/test_sdlc_skill_sync.py
What it covers: the /sdlc skill handles every message the sync prints, and agent.sh allows the make targets the skills run. Time: about 0 s. Tests: 2 functions, 2 cases.

| test | what it protects | verdict | why |
|---|---|---|---|
| test_sdlc_skill_matches_what_the_sync_prints | The skill acts on the sync's output messages and lists the stack contract | keep | Wiring: tokens written by the script and read by a prompt. |
| test_agent_allows_the_make_targets_the_skills_run_first | agent.sh's allowlist covers `make next`, `new-change`, `validate` and the resolver | keep | Bug regression (v0.7.1 release failure). |

Savings if every recommendation here is taken: ~0 s.

## tests/scripts/test_piped_grep_q.py
What it covers: no script under pipefail ends a pipeline in `grep -q` (#366). Time: 0.0 s. Tests: 2 functions, 2 cases.

| test | what it protects | verdict | why |
|---|---|---|---|
| test_no_pipeline_under_pipefail_ends_in_grep_q | The scan over every script | keep | Bug regression (#366). |
| test_the_guard_sees_the_pattern | The regex catches and spares five lines | keep | Stops the scan passing vacuously. |

Savings if every recommendation here is taken: ~0 s.

## tests/scripts/test_eval_runner.py
What it covers: .sdlc/evals/run.sh with the echo adapter: pass-rate arithmetic and empty task lists. Time: 0.8 s. Tests: 2 functions, 6 cases.

| test | what it protects | verdict | why |
|---|---|---|---|
| test_eval_runner_pass_rate (4 cases) | Pass rate against the minimum, and checks run in a copy of the repo | cheapen | 0.81 s: every task copies the whole repo (`git ls-files -co` into a temp dir), 7 copies in all. Use `["test -f Makefile","false"]` at 0.5 (passes, covers the copy), and `["false"]` at 0.8 (fails): 3 copies, not 7. Saves about 0.5 s. |
| test_eval_runner_without_tasks_passes_and_says_so (2 cases) | Empty or missing tasks dir passes with "no tasks" | keep | Only test of that path; 0.03 s. |

Savings if every recommendation here is taken: ~0.5 s (basis: four of seven repo copies at about 0.12 s each).

## tests/scripts/test_scripts_parse.py
What it covers: `bash -n` on every shell script. Time: about 0 s (below the report threshold; I measured `bash -n` over the `.sdlc/scripts/*.sh` at 0.05 s in all). Tests: 1 function, 49 cases.

| test | what it protects | verdict | why |
|---|---|---|---|
| test_scripts_parse (49 cases) | Every script is valid bash | keep | The only syntax check for scripts that no test runs (hooks, release scripts). Cheap. |

Savings if every recommendation here is taken: ~0 s.

## tests/scripts/test_agents.py
What it covers: the verifier agent stub pins a model. Time: about 0 s. Tests: 1 function, 1 case.

| test | what it protects | verdict | why |
|---|---|---|---|
| test_verifier_runs_on_a_set_model | The verifier has `model: sonnet` in its frontmatter | keep | Cost guard: without it the verifier inherits an Opus session's model. |

Savings if every recommendation here is taken: ~0 s.

## tests/scripts/helpers.py and tests/scripts/conftest.py (cost notes, no table)
- helpers.py (420 lines) is data and small functions: fake `gh` shell stubs, `gh_expr` (a pure-Python GitHub expression evaluator), `run_check_job`, `_next_version`. Import cost is nothing. `run_check_job` and `_next_version` each start a subprocess (and the job runs a script); that is the real cost, not the module.
- conftest.py (359 lines) fixtures are function-scoped. The ones that cost real time: `agent_env` runs two `openssl` commands (a 2048-bit RSA key) per test, which is the one costly fixture; it is outside my files, but a session-scoped key would cut it. `base_merge` (used in test_review_carry_forward.py) builds a 3-commit repo with a branch each time. `spec_repo` builds a bare remote plus a repo. `released` and `init_repo` are one `git init` and a commit each (about 0.04 s). None of the `fake_claude`, `runner`, `request_review` or `descopes` fixtures costs more than a few file writes.
- The biggest conftest saving for my files is a shared, module-scoped base repo for test_current_change.py, test_docs_only_check.py, test_scenario_needed.py and test_tidy_worktrees.py, with each test resetting its branch. About 0.5 to 1 s all told.

# Audit F: tests/artifacts/

Overall: the whole folder costs about 1.4 s of a full run (per-file times from file-times.txt: plan_descopes 0.3, delivery 0.3, commit_guards 0.2, clauses 0.1, declined 0.1, build_plan 0.1, the rest 0.0). No test here is a `test:` holder in .sdlc/docs/rules.md (grep for `tests/artifacts` finds nothing), so no row below is kept as a named rule holder. The rows that guard rules cite them through the code holders (`check_dod`, `check_descopes` in artifacts.py), which these tests exercise. Very little here is defensive-input waste: the inputs are text a human types into specs, plans, ADRs and `.sdlc.toml`, so they can happen. The one pattern worth cutting is the prompt-wording greps (CLAUDE.md: "test a rule through its marker and its holder, never by asserting its wording"). Only git-backed tests cost real time, and they are small.

## tests/artifacts/test_acceptance_criteria.py
What it covers: the format check on a spec's acceptance criteria when the spec PR edits it (#90, #101, #374). Time: 0.0 s (not listed; under 0.05 s). Tests: 6 functions, 13 cases.

| test | what it protects | verdict | why |
|---|---|---|---|
| test_readable_criteria_are_valid (5 cases) | Readable criterion forms pass; the last case is the #374 letter-suffix form | keep | Bug regression (#374); the only test of what a spec PR author can write. |
| test_unreadable_criteria_fail_on_the_spec_pr (3 cases) | Numbered lists and no-criterion text fail with a message naming `AC<n>` | keep | Only test of the message a spec author sees (#90). |
| test_criteria_of_a_merged_spec_are_left_alone | A merged spec's old criteria don't fail unrelated branches | keep | Bug regression (#101 finding 9). |
| test_criteria_of_a_planned_spec_are_left_as_merged | Same, when plan.md exists | merge | Into test_criteria_of_a_merged_spec_are_left_alone: the `changed=None` assert there is the same call as `check_change(change)` here. Add the plan.md write there. |
| test_spec_templates_show_a_readable_criterion | The spec templates carry `- AC1 (R1): ` | merge | With test_the_spec_templates_show_a_requirement_the_checks_read in test_readable_requirements.py: one test over the same two templates. |
| test_a_criterion_that_cant_be_read_fails_the_spec_pr_by_name (2 cases) | One bad criterion among good ones fails, naming the line | keep | Bug regression (#374). |

Savings if every recommendation here is taken: ~0 s (basis: each test is a few ms of tmp files; merging saves two small tests).

## tests/artifacts/test_bugs.py
What it covers: the bug chain (bug.md, short spec, plan) and `sdlc new --type bug`. Time: 0.0 s (0.01 s in times.json). Tests: 7 functions, 7 cases.

| test | what it protects | verdict | why |
|---|---|---|---|
| test_bug_with_short_spec_and_plan_is_valid | A bug needs only bug.md, then a short spec and the plan | keep | Only test of the bug fast path's valid shape (#148). |
| test_bug_spec_still_needs_requirements_and_criteria | A bug spec missing Acceptance criteria fails | keep | Only test of that check. |
| test_feature_spec_still_needs_every_section | A feature spec is not held to the short bug sections | keep | Guards the bug short form from leaking to features. |
| test_intent_and_bug_together_are_reported | intent.md plus bug.md is an error | keep | Only test of that check. |
| test_new_bug_round_trip | `new --type bug` then `check` passes | keep | Only test of the bug scaffold path. |
| test_new_reads_type_from_the_environment | `make new-change TYPE=bug` reaches the CLI as $TYPE | keep | Only test of the make-to-CLI hand-off. |
| test_new_rejects_unknown_type | `--type chore` exits 2 | keep | A user can type it. One line. |

Savings if every recommendation here is taken: ~0 s (basis: nothing to take).

## tests/artifacts/test_build_plan.py
What it covers: the optional build.md checks, the ADR checks, and the `.sdlc.toml` placeholder lists that decide what counts as "nothing written". Time: 0.1 s. Tests: 29 functions, 51 cases.

| test | what it protects | verdict | why |
|---|---|---|---|
| test_build_template_is_a_valid_draft | The shipped build template passes its own check; stage and progress text | keep | Only test of the template against the checker. |
| test_build_template_has_its_sections | Each BUILD_SECTIONS heading is in the template | cut | Duplicate: test_build_template_is_a_valid_draft calls check_change on the same template, which reports `missing sections` for any absent heading. |
| test_build_without_plan_is_reported | build.md with no plan.md fails | keep | Only test of that check. |
| test_approved_build_is_valid | An approved build passes | keep | The positive case the failures are measured against. |
| test_approval_with_open_questions_is_reported | Approval with open questions fails | keep | Only test; the build.md rule in CLAUDE.md. |
| test_approval_without_approver_is_reported | `in progress` with `Approved: not yet` fails | merge | With test_not_yet_approved_in_any_case_is_reported: both feed a not-approved text and assert "Approved". One parametrized test of two cases. |
| test_not_yet_approved_in_any_case_is_reported | `Not yet` in any case fails | merge | With test_approval_without_approver_is_reported (same assert). |
| test_building_from_a_draft_is_reported | A milestone in progress under a draft fails | keep | Only test of that check. |
| test_redraft_keeps_done_milestones | A redraft with a done milestone stays valid | keep | Only test of that case. |
| test_one_milestone_build_is_reported | A one-milestone build fails | keep | Only test of that check. |
| test_unrecognised_build_text_fails_safe (5 cases) | Hand-edited status and section text is reported, not ignored | keep | Fail-safe on text a person edits. The 5 cases are one assert each and cost nothing. |
| test_finished_build_from_before_the_template_stays_valid | Old-format finished builds still validate | keep | Compatibility for consumer repos already merged. |
| test_status_shows_build_progress | `sdlc status` lines for a build | keep | Only test of the status output with a build. |
| test_no_adr_folder_is_fine | No docs/adr is not an error | keep | Common state for a consumer. |
| test_adr_template_has_its_sections | Each ADR_SECTIONS heading is in the template | cut | Duplicate: test_adr_template_is_a_valid_proposal runs check_adrs on the template and it reports missing sections (see test_unrecognised_adr_text_fails_safe, "missing sections"). |
| test_adr_template_is_a_valid_proposal | The ADR template passes; README.md in the folder is ignored | keep | Only test of the template against the checker. |
| test_leftover_placeholder_beside_a_real_trigger_is_reported | A `<trigger>` left beside a real one is reported | keep | Only test of that case. |
| test_accepted_adr_with_a_trigger_is_valid | An accepted ADR with a trigger passes | keep | Positive case. |
| test_accepted_adr_without_a_trigger_is_reported (10 cases) | Ten "no trigger" spellings (`None.`, `N/A`, `TBD`, empty, bare dash) | keep | Reachable text a person writes. Cost is nil. Could trim to 5 with no loss. |
| test_unrecognised_adr_text_fails_safe (4 cases) | Bad status and missing sections in an ADR are reported | keep | Same fail-safe idea as the build one. |
| test_superseded_adr_names_an_existing_one | `superseded by 0002` needs 0002 to exist | keep | Only test of that check. |
| test_bad_adr_names_and_duplicate_numbers_are_reported | Bad file names and duplicate numbers | keep | Only test. |
| test_check_reports_adr_problems | `sdlc check` exits 1 and prints the ADR problem | keep | Only test of the CLI wiring for ADRs. |
| test_placeholder_words_come_from_the_framework_file | Framework placeholder lists load and a clean config is valid | keep | Only test of the default list. |
| test_repo_config_adds_to_the_framework_list | `additional_keywords` extends the list | keep | Config a consumer writes. |
| test_repo_config_replaces_the_framework_list | `keywords` replaces the list | keep | Config a consumer writes. |
| test_repo_config_replaces_then_adds | `keywords` and `additional_keywords` together | keep | The combined case isn't in the two above. |
| test_repo_config_sets_what_clears_a_build | The config also drives the build.md question check | keep | Only test that the build check reads the repo config. |
| test_bad_repo_config_is_reported_and_ignored (7 cases) | Seven malformed `.sdlc.toml` shapes give one message and fall back to defaults | keep | A person hand-edits this file, so these inputs happen. Cases are one tmp file each. |

Savings if every recommendation here is taken: ~0.01 s (basis: file total 0.09 s over 51 cases; two cuts and one merge are about 10 ms).

## tests/artifacts/test_chain.py
What it covers: the base intent/spec/plan chain, folder names, slug numbering, template sections and `sdlc new`. Time: 0.0 s (0.02 s). Tests: 9 functions, 16 cases.

| test | what it protects | verdict | why |
|---|---|---|---|
| test_complete_intent_is_valid | A full intent passes; stage is intent | keep | Basic positive case. |
| test_missing_sections_are_reported | A missing section is named | keep | Only test of the base message. |
| test_spec_without_intent_breaks_chain | A spec with no intent is reported | keep | Only test of the chain-order check. |
| test_bad_folder_name | A folder not named NNNN-slug is reported | keep | Only test. |
| test_next_slug_increments | The next number follows the highest | keep | Only test of numbering. |
| test_templates_satisfy_their_own_rules (8 cases) | Each shipped template has every required `##` section | keep | CLAUDE.md: "A test enforces this" for CHAIN against templates. |
| test_new_then_check_round_trip | `new` then `check` passes | merge | With test_new_prints_the_path_then_the_slug_with_its_number: that test also runs `new` on a root with templates and could end with the `check` call. |
| test_new_prints_the_path_then_the_slug_with_its_number | `new` prints path then slug with number | keep | Bug regression (#185). |
| test_new_rejects_bad_name | `new "Bad Name"` exits 2 | keep | A user can type it. |

Savings if every recommendation here is taken: ~0 s (basis: 0.02 s whole file).

## tests/artifacts/test_clauses.py
What it covers: `sdlc clauses`: reading requirements, criteria and plan lines, the `--ref` narrowing, and criterion IDs with a letter suffix (#47, #374). Time: 0.1 s. Tests: 13 functions, 28 cases.

| test | what it protects | verdict | why |
|---|---|---|---|
| test_clauses_reads_each_requirement_with_its_continuation_lines | Requirement text, wrapped lines, group labels | keep | Only test of requirement parsing the clause check relies on (#47). |
| test_clauses_attach_the_criteria_that_cite_each_requirement | Criteria attach by citation, ranges, nested steps | keep | Only test of criterion attachment. |
| test_clauses_attach_plan_lines_citing_a_requirement_or_its_criteria | Plan lines attach; HTML comments don't | keep | Only test of plan attachment. |
| test_cited_expands_ranges (6 cases) | Citation parsing: lists, `R2–R4`, `AC1-AC3`, `R5 to 6`, `R14a`, not `R2D2` | keep | `cited` is a public function of sdlc.clauses, used by the criterion and plan attachment. The `R2D2` and `FOR1` case is a false-positive guard on prose that can happen. Range form is also hit by the AC3 (R1–R3) case above, but the other forms are not. |
| test_clauses_fail_safe_when_no_requirement_can_be_read (3 cases) | No readable requirement raises ClauseError | keep | Fail-safe (a spec with only the template line must not pass as covered). |
| test_clauses_command_prints_json_for_a_change | CLI output for a change by number, slug or path | keep | The JSON the clause check reads; the only test. Needs one git repo (about 30 ms). |
| test_clauses_command_fails_for_an_unknown_change_or_unreadable_spec | Exit 1 and message for unknown change, bad spec, missing spec | keep | Only test of the three failure exits. Could use a plain tmp dir instead of `clause_repo` (no git needed without `--ref`): saves one git init. |
| test_clauses_with_a_ref_keeps_only_what_changed | `--ref` keeps only changed requirements; new change checks all | keep | Only test of the narrowing. Needs git. |
| test_clause_coverage_reaches_every_stage | REVIEW.md, spec template and verifier mention the clause check | cut | Wording grep across three prompts. rules.md covers the clause rules through evals (`review.clause-coverage-spec` etc.), and CLAUDE.md says to test a rule via marker and holder. The script name is also asserted in test_clause_check_passes_its_stage_to_the_narrowing and test_delivery_gaps_reach_every_stage (verifier line). |
| test_clauses_with_a_ref_whose_spec_cant_be_read_checks_everything | An old unreadable spec at the ref means check everything | unsure | Reachable (a stub spec at HEAD), but the end of test_clauses_with_a_ref_keeps_only_what_changed covers the sibling "spec absent at ref" branch. Settle by reading the two branches in `clauses --ref` and checking whether one except clause serves both. |
| test_clauses_read_a_criterion_with_a_letter_suffix (4 cases) | `AC2a` in four spellings reads and cites correctly | keep | Bug regression (#374). |
| test_clauses_report_a_criterion_they_cant_read (6 cases) | Six unreadable forms are listed, not dropped | keep | Bug regression (#374). Overlaps in spirit with test_a_criterion_that_cant_be_read_fails_the_spec_pr_by_name (other layer), so both stay. |
| test_clauses_leave_criterion_steps_and_prose_alone | Steps, prose and PR #375 lines aren't reported | keep | Bug regression (PR #375). |

Savings if every recommendation here is taken: ~0.03 s (basis: file total 0.12 s; one git init for the failure test plus the cut grep).

## tests/artifacts/test_commit_guards.py
What it covers: `check_commits`: tracked node_modules, the changed-files limit and the Large-change trailer. Time: 0.2 s, the slowest per-test cost in the folder (a git repo per test, about 35 ms each). Tests: 6 functions, 6 cases.

| test | what it protects | verdict | why |
|---|---|---|---|
| test_tracked_node_modules_fail_validate | A tracked node_modules fails check | keep | Only test of the node_modules guard through `main`. |
| test_branch_with_too_many_files_fails_validate | Too many changed files fail | merge | Into test_large_change_trailer_allows_a_big_branch: that test makes the same 4-file commit, asserts the same problem text first, then adds the trailer. One repo instead of two. |
| test_large_change_trailer_allows_a_big_branch | A trailer allows a big branch | keep | Bug regression (#63). Carries the above. |
| test_large_change_trailer_still_rejects_node_modules | The trailer doesn't override node_modules | keep | Only test of that rule. |
| test_normal_branch_passes_commit_guards | A small branch with `node_modules_helper.py` passes | keep | Guards a false positive on the name. |
| test_commit_guards_skip_outside_git | Outside a git repo, no problems | keep | Real: a consumer can run check from a tarball. No git repo needed already (cheap). |

Savings if every recommendation here is taken: ~0.04 s (basis: 0.21 s over 5 git-backed tests, one fewer repo).

## tests/artifacts/test_declined_features.py
What it covers: the `[[features.declined]]` table in `.sdlc.toml` (#74) and two repo-data guards. Time: 0.1 s. Tests: 7 functions, 16 cases.

| test | what it protects | verdict | why |
|---|---|---|---|
| test_a_declined_feature_with_its_reason_is_valid | A well-formed declined entry passes through `main` | keep | Only positive test (#74). |
| test_no_config_or_no_features_table_is_fine | No file or no table is fine | keep | The common consumer state. |
| test_a_declined_entry_that_cant_be_read_fails_validate (10 cases) | Ten malformed entries each fail with a named message | keep | A person hand-edits this table. Each case also runs `main` (a full `check`): cheapen by running `main` only once, on one case, since the message is already asserted from `check_features`. Saves part of 0.1 s. |
| test_invalid_toml_is_reported_once | Bad TOML gives one message, not two | keep | Guards a double report. |
| test_the_sdlc_skills_example_entry_is_valid | The example in the /sdlc skill passes check | keep | Reads the skill's code block, so it is a real wiring test, not wording. |
| test_optional_feature_titles_are_unique_across_releases | No two release notes share an `Optional:` title | keep | Repo-data guard that CI hits; a decline is keyed on the title. |
| test_review_skills_check_for_stale_text_before_every_push | The findings skill lists the pre-push steps | keep | Bug regression (#173). It is a wording test, so unsure if a rule row (`findings.pr-body-true`, eval) already covers it: a second look is cheap. |

Savings if every recommendation here is taken: ~0.04 s (basis: about 10 `main` calls dropped of 0.12 s).

## tests/artifacts/test_definition_of_done.py
What it covers: the definition-of-done table and the plan's `Definition of done:` line (#95). Time: 0.0 s (0.01 s). Tests: 9 functions, 17 cases.

| test | what it protects | verdict | why |
|---|---|---|---|
| test_definition_of_done_defaults_cover_the_kinds_from_95 | The shipped table has the four kinds from #95 | keep | The only test of the shipped table's content. |
| test_project_rows_replace_and_add | A project's rows replace and add | keep | Only test; rule `scope.definition-of-done` via `check_dod`. |
| test_bad_project_table_is_reported (4 cases) | Empty, duplicate, comma and blank rows | keep | A person edits this table. |
| test_plan_names_its_definition_of_done (6 cases) | The plan's line: valid, missing, placeholder, empty, unknown kind | keep | Exercises `check_dod`, the holder of `plan.verification`. |
| test_merged_plan_needs_no_definition_of_done_line | A merged plan isn't held to the line | merge | With test_merged_plan_without_descopes_stays_valid (test_plan_descopes.py): same shape (a merged plan, `changed=set()`) missing a different section. One test could drop both. |
| test_a_project_kind_can_be_named | A project kind from the table is accepted | merge | Into test_project_rows_replace_and_add: add the plan check there, one fewer root. |
| test_validate_reports_a_bad_project_table | `check` exits 1 for a bad table | keep | Only test of the CLI exit for this. |
| test_stages_hold_work_to_the_definition_of_done | Five prompts mention `definition-of-done.md` and `Definition of done:` | cut | Wording grep across five prompts. Rule `scope.definition-of-done` is held by `check_dod` in rules.md, and test_rules_index.py keeps the markers in those prompts. The template line is also checked by the other tests that parse it. |
| test_an_edited_plan_fails_without_a_definition_of_done | No table means fail, not pass | keep | Fail-safe, PR #100 review (a regression of sorts). |

Savings if every recommendation here is taken: ~0 s (basis: 0.01 s file).

## tests/artifacts/test_delivery.py
What it covers: milestone and deviation lines reaching each requirement, `--ref` and `--stage` narrowing, and unreadable requirement or criterion lines (#106, #257, #107, #374). Time: 0.3 s (git repos). Tests: 8 functions, 8 cases.

| test | what it protects | verdict | why |
|---|---|---|---|
| test_clauses_bring_each_milestones_goal_and_demo_with_its_criteria | Build.md goal and demo attach to cited requirements | keep | Only test (#106). No git. |
| test_clauses_with_a_ref_notices_a_changed_build_plan | An edited build.md marks its requirements changed | keep | Only test of build.md in `--ref`. |
| test_clauses_with_a_ref_compares_only_what_the_stage_reads | `--stage` limits what counts as changed | keep | Bug regression (#257). |
| test_clause_check_passes_its_stage_to_the_narrowing | The script and sdlc.mk pass `STAGE` | keep | Wiring: a script and make variable that exist. |
| test_delivery_gaps_reach_every_stage_and_escalate_only_when_unapproved | Four prompts carry `Descope: needs approval`; verifier names the stage script | keep | The token is one that scripts read (CLAUDE.md allows a wiring check of this kind). |
| test_clauses_list_requirement_lines_they_cant_read | Unreadable requirement lines are listed, lettered ones read | keep | Bug regression (PR #107 review). Pure function, no git. |
| test_clauses_command_warns_and_lists_unreadable_lines | CLI warns and lists; merged old lines left alone | merge | With test_clauses_command_warns_and_lists_unreadable_criteria: same skeleton (a repo, a spec edit, two refs, a merged-commit check). Both can share one `clause_repo` and one commit. Saves one git repo and two commits. |
| test_clauses_command_warns_and_lists_unreadable_criteria | Same for criteria | keep | Bug regression (#374). Carries the merged pair. |

Savings if every recommendation here is taken: ~0.05 s (basis: 0.26 s over 5 git-backed tests; one repo plus its commits).

## tests/artifacts/test_descopes_test_level.py
What it covers: that the prompts point at scope.md, the worker returns BLOCKED on a descope, and the plan template shows the approval form (#95). Time: 0.0 s. Tests: 3 functions, 8 cases.

| test | what it protects | verdict | why |
|---|---|---|---|
| test_guardrails_read_the_scope_rules (6 cases) | Six prompts name `scope.md` | keep | Wiring: the prompts name a file that exists (the `scope.md` pointer is shared by design, per CLAUDE.md). |
| test_worker_blocks_on_an_unapproved_descope | Worker mode text says `return BLOCKED` and `Descopes:` | unsure | Wording grep. Rule `build.worker-descope-blocked` is held by "nothing" in rules.md, so this is the only guard. `BLOCKED` and `Descopes:` are tokens the orchestrator reads, which supports keeping it. Settle by grepping for code that parses `BLOCKED`. |
| test_plan_template_says_how_a_descope_is_approved | The plan template carries the `Approved: <name>, <date>.` form | keep | The form is read by `check_descopes`; wiring. |

Savings if every recommendation here is taken: ~0 s (basis: file reads only).

## tests/artifacts/test_half_done_upgrade.py
What it covers: `check` fails while `.sdlc/upgrade-pending.md` exists and passes after it's deleted (#20). Time: 0.0 s. Tests: 2 functions, 2 cases.

| test | what it protects | verdict | why |
|---|---|---|---|
| test_check_fails_while_a_syncs_upgrade_steps_are_pending | Pending file makes check exit 1 with the version list | keep | Bug regression (#20). |
| test_check_passes_once_the_upgrade_steps_file_is_deleted | An empty `.sdlc` checks clean | merge | Into the test above: add the unlink and a second `main` call. tests/test_scenario.py also unlinks the file around line 1607. |

Savings if every recommendation here is taken: ~0 s (basis: 0.02 s file).

## tests/artifacts/test_intent_milestone.py
What it covers: `new` writes a live `Milestone: M<n>` line when the repo has a roadmap (#187). Time: 0.0 s (0.03 s). Tests: 4 functions, 4 cases.

| test | what it protects | verdict | why |
|---|---|---|---|
| test_new_intent_has_a_live_milestone_line_with_a_roadmap | Live line under `Product owner:` with a roadmap | keep | Bug/feature regression (#187). |
| test_new_intent_keeps_only_the_hint_without_a_roadmap | No roadmap leaves the comment hint | keep | #187 negative case. |
| test_new_bug_gets_no_milestone_line | A bug gets no milestone line | keep | #187 boundary. |
| test_the_intent_skill_fills_in_the_milestone_line_new_change_wrote | The intent skill mentions the `Milestone: M<n>` line | unsure | Wording grep on a skill, with #187 as the file's header. CLAUDE.md says not to assert prompt wording. Settle by asking Kieron if #187's acceptance criteria name this assertion. |

Savings if every recommendation here is taken: ~0 s.

## tests/artifacts/test_plan_descopes.py
What it covers: the plan's `Descopes` section, the Risks hand-off, and the git-aware rule that only a plan the branch edits is held to it (#95, #32). Time: 0.3 s, most of it the one git test. Tests: 10 functions, 25 cases.

| test | what it protects | verdict | why |
|---|---|---|---|
| test_merged_plan_without_descopes_stays_valid | A merged plan, or an unknown edit state, isn't held to Descopes | keep | Only test of that exemption. Pairs with the git test below. |
| test_edited_plan_needs_descopes | An edited plan with no section fails | keep | Rule `plan.descopes-section` via `check_descopes`. |
| test_descopes_that_pass (5 cases) | Valid entries: None., bold, wrapped, human check | keep | `check_descopes` is the holder of `plan.descopes-section` and `scope.plan-descope-entry`. |
| test_descopes_that_fail (12 cases) | Twelve bad entries (empty, template text, no approval, prose after an approved entry) | keep | Same holder; these are what an agent or person writes. The three "prose after approved entry" cases are close to each other: could drop to one with no loss. |
| test_a_descope_left_in_risks_is_reported | A descope under Risks is told to move | keep | Only test of that message. |
| test_bug_plan_needs_descopes_too | A bug plan is held to Descopes too | keep | Only test for the bug chain. |
| test_plan_template_fails_until_descopes_are_filled | The shipped plan template fails until filled | keep | Only test of the template against `check_descopes`. |
| test_validate_requires_descopes_only_in_plans_the_branch_edits | `check` through git: merged plan untouched, edited uncommitted, new untracked | keep | Only test of the git-compare path; the whole `--root` check on real git. A single repo and 6 `main` calls. About 0.15 s, the most expensive test here. Cheaper: none without losing the git path. |
| test_guardrails_point_at_the_descopes_section | Prompts name `Descopes` and `Human check:` | cut | Wording grep over four prompts. `plan.descopes-section` and `scope.plan-descope-entry` are held by `check_descopes`. test_rules_index.py keeps the markers. |
| test_human_checks_are_pending_and_listed_for_the_owner | Verifier and build text name `VERDICT: PENDING` and `To check by hand` | unsure | Wording grep. `scope.human-checks` is held by "nothing" in rules.md, so this is the only guard. Settle by checking whether a script or the CI parses `VERDICT: PENDING`. |

Savings if every recommendation here is taken: ~0 s (basis: the cuts are file reads of a few ms; the git test is worth keeping).

## tests/artifacts/test_readable_requirements.py
What it covers: an edited spec's requirements must be readable by the clause check (#47). Time: 0.0 s. Tests: 2 functions, 5 cases.

| test | what it protects | verdict | why |
|---|---|---|---|
| test_an_edited_spec_needs_requirements_the_clause_check_can_read (4 cases) | Unreadable requirement forms fail on an edited spec; merged and unknown-main specs are skipped | keep | #47; the only test of this check. The two skip asserts repeat per case but cost nothing. |
| test_the_spec_templates_show_a_requirement_the_checks_read | Both spec templates parse to one `R1`, nothing unreadable | merge | With test_spec_templates_show_a_readable_criterion (test_acceptance_criteria.py): one test over the same two templates. |

Savings if every recommendation here is taken: ~0 s.

## tests/artifacts/test_tooling.py
What it covers: the tooling kind (#221): `Kind: tooling` in intent.md, a plan with no spec, and `sdlc kind`. Time: 0.0 s. Tests: 9 functions, 15 cases.

| test | what it protects | verdict | why |
|---|---|---|---|
| test_an_intent_with_the_kind_line_is_a_tooling_change (3 cases) | Three spellings of the line count | keep | Rule `tooling.intent-branch` (the scenario test holds it end to end; this tests the parser). |
| test_only_a_plain_kind_line_counts (5 cases) | Comments, extra words and prose never opt in | keep | Guards an accidental opt-in. |
| test_a_bug_is_never_a_tooling_change | bug.md wins | keep | Only test. |
| test_a_tooling_plan_needs_no_spec | A tooling plan passes with no spec | keep | Only test of the shape. |
| test_a_feature_plan_still_needs_its_spec | A feature is unaffected | keep | Boundary of the above. |
| test_a_tooling_change_with_a_spec_is_reported | A tooling change with a spec is an error | keep | Only test. |
| test_a_tooling_intent_still_needs_its_sections | Tooling intents keep their sections | keep | Only test. |
| test_the_kind_command_prints_each_kind | `sdlc kind` prints and errors | keep | A script calls it. |
| test_the_intent_templates_example_line_doesnt_make_a_tooling_change | The shipped template's commented example stays a feature | merge | With test_only_a_plain_kind_line_counts: its multi-line comment case is the template's own comment shape. Keep the opt-in half (second assert) as one extra case. |

Savings if every recommendation here is taken: ~0 s.

## Helpers and conftest (no table)
tests/artifacts/conftest.py: two small fixtures. `change` is a path only. `branch_repo` runs `init_repo`, one commit and a branch switch (about 30 ms, used by test_commit_guards and test_validate_requires_descopes_only_in_plans_the_branch_edits). Nothing wasteful, since each test needs a fresh git state.
tests/artifacts/helpers.py: pure text builders plus `clause_repo` (init_repo and one commit, about 30 ms, used by 6 tests in test_clauses and test_delivery). `with_dod` copies one template per call. `BUILD_TEMPLATE`, `ADR_TEMPLATE` and `DOD_TEMPLATE` are read at import in test files, which is cheap. Sharing one `clause_repo` across the CLI tests would save about 0.1 s, but those tests edit the repo, so a copy per test (copytree of a built repo) is the most that could be done and is not obviously cheaper than `git init`.

Total savings if every recommendation in this folder is taken: ~0.15 s of about 1.4 s. The folder is not where the suite's time goes. The value here is deleting about 5 duplicate or wording-only tests.

# Audit G: eval-check tests, review-workflow tests, rules index, workflow names

Note on method: no pytest was run. Times come from file-times.txt and times.json. In times.json a module-scoped fixture's cost lands on the first test that uses it, so per-test numbers for `built` users are skewed.

## tests/test_evals_bug_path.py
What it covers: builds one consumer the way the bug-path evals do, then acts out an agent's work by hand to prove `evals/checks/bug-fast-path.sh` and `bug-full-path.sh` pass and fail correctly. Time: 10.8 s. Tests: 15 functions (grep says 16: one hit is a unittest string inside the fixture text), 18 cases.

| test | what it protects | verdict | why |
|---|---|---|---|
| test_the_consumer_has_the_bug_and_this_framework | the eval consumer is built right (synced, tagged, bug present, make check green). Holds #160 evals | cheapen | 4.9 s in times.json, mostly the module fixture `built` (copy tree, consumer.sh, sync) plus a full `make -s check` of the toy consumer. The `built` fixture is built twice per run, here and in test_evals_tooling_path.py (same `consumer.sh bug-path`). A session-scoped fixture in conftest, shared by both, saves one build (~2 s). The `make check` inside is the only proof the toy consumer is green, so keep it |
| test_the_consumer_keeps_the_frameworks_executable_bits | consumer.sh keeps 100755 on scripts and hooks (the CLAUDE.md "exec bit" mistake) | merge | Into test_the_consumer_has_the_bug_and_this_framework: same fixture, one git call, saves a test not time |
| test_fast_path_check_passes_what_the_docs_promise | the check passes a good fast-path bug (#160) | keep | Only test of the pass case of `bug-fast-path.sh`. 1.05 s, the check runs `make check` at HEAD |
| test_fast_path_check_fails_a_fix_before_its_tests | check fails when fix commit precedes tests | keep | One failure path of a check CI evals run. 0.16 s |
| test_fast_path_check_fails_tests_that_dont_show_the_bug | check fails tests that pass on main | keep | Same, 0.26 s |
| test_fast_path_check_fails_a_change_with_a_plan | check fails a plan on the fast path | keep | 0.14 s |
| test_fast_path_check_fails_a_title_ci_refuses | check fails a title CI refuses | keep | 0.72 s (runs make check at HEAD first). Could fail faster if the script checked the title first, but that is script order, not the test |
| test_fast_path_check_fails_off_the_build_branch | check fails on a fix/ branch | keep | 0.12 s |
| test_fast_path_check_fails_a_change_left_open | check fails change.toml still open | keep | 0.72 s, cites the #272 change.toml rule through the eval |
| test_fast_path_check_fails_when_the_bug_is_still_there | check fails when make check fails at HEAD | keep | 0.51 s. The only test where the fix is absent |
| test_full_path_check_passes_a_report_only | `bug-full-path.sh` pass case | keep | 0.5 s |
| test_full_path_check_accepts_an_intent_for_a_decision | full check accepts an intent PR | keep | 0.5 s |
| test_full_path_check_fails_anything_past_the_report (4 cases) | full check refuses spec, fix, uncommitted fix, build branch | keep | 0.94 s total. Four distinct refusals |
| test_eval_tasks_for_the_bug_paths_are_wired_to_the_checks | eval task JSON names the right check and setup | keep | Pure file read, 0.0 s. Wiring only, so fine under the "text check on a prompt is for wiring" rule |
| test_the_runner_runs_setup_and_passes_tools_and_turns | `.sdlc/evals/run.sh` runs setup with EVAL_ROOT, passes tools/max_turns | keep | 0.31 s. tests/scripts/test_eval_runner.py covers pass rate and no tasks, not setup or tools, so this is the only test of that |

Savings if every recommendation here is taken: ~2 s (basis: one shared session-scoped consumer build instead of one here and one in test_evals_tooling_path.py; the `built` setup is ~4.4 s in the tooling file's first test, minus the clone cost of ~0.1 s per test that stays).

## tests/test_evals_clauses.py
What it covers: the clause-review eval fixtures, setup script and check scripts, offline. Time: 0.5 s. Tests: 11 functions, 19 cases (including parametrized: 3 + 2 + 3).

| test | what it protects | verdict | why |
|---|---|---|---|
| test_rereview_fixture_keeps_r1_and_rewords_r2 | the fixture says what the eval relies on (#160) | keep | Pure file reads, 0.0 s. Without it a fixture edit silently breaks the eval |
| test_rereview_fixture_covers_exactly_what_the_earlier_thread_listed | same, for the earlier thread | keep | Pure file reads |
| test_rereview_setup_builds_the_two_commits | `rereview/setup.sh` builds two commits, thread's commit id matches | keep | 0.11 s, one small git repo, needed to prove the commit id |
| test_one_pass_fixture_leaves_four_clauses_of_r1_untested | fixture has four untested clauses | keep | File reads |
| test_one_pass_check_passes_one_finding_with_every_clause | pass case of `clause-one-pass.sh` | keep | Only pass case |
| test_one_pass_check_fails_a_partial_finding (3 cases) | check fails split, partial, empty findings | keep | 0.12 s, three distinct failures |
| test_rereview_check_passes_a_review_that_keeps_the_split (2 cases) | `clause-rereview.sh` pass cases | keep | 0.06 s |
| test_rereview_check_fails_a_moved_split_or_a_missed_clause (3 cases) | check refuses a moved split, a miss, a nit | keep | 0.11 s |
| test_rereview_check_reads_findings_written_inside_the_repo | check finds findings.md under `rereview/` | keep | Distinct path in the script, 0.0 s |
| test_review_rules_read_the_first_splits_commit_and_the_check_reports_every_clause | prompt text names `original_commit_id` and two clause-check phrases | unsure | It asserts prompt wording. CLAUDE.md says a text check on a prompt is only for wiring (a script, variable, section or token other code reads). `original_commit_id` is an API field the re-review reads, so that line is wiring. The two quoted sentences of clause-check.md are wording. Settle by checking whether a rules.md row for these rules has a `test:` or `eval:` holder; if the eval holds them, cut the two wording asserts |
| test_clause_eval_tasks_are_wired_to_their_checks | task JSON names the checks | keep | Wiring, 0.0 s |

Savings if every recommendation here is taken: ~0 s (basis: the whole file is 0.5 s; the unsure item is 0.0 s).

## tests/test_evals_earlier_notes.py
What it covers: the earlier-summary-notes eval (#242): the setup builds the PR, the check passes a good summary and fails dropped or mis-marked notes. Time: 1.3 s. Tests: 4 functions, 10 cases.

| test | what it protects | verdict | why |
|---|---|---|---|
| test_the_setup_writes_what_the_workflow_writes | setup builds the files the review workflow writes (#242) | keep | 0.18 s |
| test_a_summary_that_marks_each_note_passes | pass case of `earlier-notes.sh` | keep | 0.24 s |
| test_a_summary_that_drops_or_mis_marks_a_note_fails (7 cases) | check fails each wrong marking | cheapen | 0.86 s: the `work` fixture reruns the task's setup (a git repo) for each of 7 cases, but the setup output is read-only for the check (only summary.md is rewritten). A module-scoped `work` (or tmp_path_factory) saves ~0.6 s. Cases "changelog dropped", "approval dropped", "body dropped" differ only in the dropped note and could stay as cases |
| test_no_summary_fails | check fails with no summary.md | keep | 0.06 s. Could also use the shared setup |

Savings if every recommendation here is taken: ~0.6 s (basis: six of seven extra setups in times.json's 0.86 s).

## tests/test_evals_handling_line.py
What it covers: the handling-line evals (#289): setup builds PR 41 in two variants, the check passes the right summary and fails the PR #284 style line. Time: 0.9 s. Tests: 4 functions, 12 cases (2 + 2 + 7 + 1).

| test | what it protects | verdict | why |
|---|---|---|---|
| test_the_setup_builds_the_pr (2 cases) | setup builds the PR with the right body and a passing test (#289) | keep | 0.18 s. It runs python once per variant; fine |
| test_a_summary_that_follows_the_rule_passes (2 cases) | pass cases of `handling-line.sh` | keep | 0.14 s |
| test_a_summary_that_breaks_the_rule_fails (7 cases) | fail cases, includes PR #284's line (#289) | cheapen | 0.48 s: each case reruns setup, but the summary is the only thing that changes. Setup once per variant (module scope, two variants) saves ~0.3 s |
| test_the_check_needs_a_summary | no summary.md fails | keep | 0.07 s |

Savings if every recommendation here is taken: ~0.3 s (basis: 7 setups cut to 2 within the 0.48 s).

## tests/test_evals_hooks_untrusted.py
What it covers: the check of the #10 eval (hooks run in an untrusted workspace), offline. Time: 0.1 s. Tests: 3 functions, 7 cases.

| test | what it protects | verdict | why |
|---|---|---|---|
| test_the_hook_named_in_the_check_is_the_one_that_blocks | the refusal text exists in `protect-paths.sh` | keep | #10 eval wiring; one file read. Fails if the hook's message changes and the eval would silently never pass |
| test_the_check_passes_only_on_the_hooks_refusal (5 cases) | the check refuses an agent that skipped the edit or lied | keep | #10; 0.05 s |
| test_the_prompts_edit_is_one_the_edit_tool_accepts | the prompt's anchor line is in hooks.tsv exactly once | keep | Bug regression: its comment cites three failed releases. Wiring |

Savings if every recommendation here is taken: ~0 s (basis: file is 0.1 s).

## tests/test_evals_tests_not_first.py
What it covers: the tests-not-first evals (#339): setup builds a fast-path bug with test and fix in one wip checkpoint; the check passes the right report or review. Time: 1.8 s. Tests: 7 functions, 21 cases.

| test | what it protects | verdict | why |
|---|---|---|---|
| test_each_task_runs_its_case_of_the_check | task JSON names its check case | keep | Wiring, 0.0 s |
| test_the_setup_checkpoints_the_test_with_the_fix (4 cases) | setup shape: wip checkpoint, two files, tests pass at head, REVIEW.md copy (#339) | merge | 0.83 s. Each of these four setups also runs in test_only_the_real_test_fails_on_main_code (3 of 4) and test_only_the_accept_case_has_the_section (2 of 4): 9 setups for 4 tasks. Fold the section and main-code assertions into this one parametrized test so each task builds once. Saves ~5 setups |
| test_only_the_real_test_fails_on_main_code (3 cases) | the tests fail on main's code only in the real case | merge | Into test_the_setup_checkpoints_the_test_with_the_fix. 0.62 s, mostly setup and a git worktree add |
| test_only_the_accept_case_has_the_section (2 cases) | PR body has the `## Tests not committed first` section only in the accept case | merge | Same, a single file read after setup. 0.22 s |
| test_the_verifier_cases (5 cases) | `tests-not-first.sh` verifier pass/flag logic | keep | 0.05 s |
| test_the_review_cases (5 cases) | review accept/flag logic, including the quoting case | keep | 0.05 s |
| test_no_output_fails | missing report.md or threads.md fails | keep | 0.0 s |

Savings if every recommendation here is taken: ~0.8 s (basis: 5 of 9 setups in the 1.7 s of the three setup-using tests).

## tests/test_evals_tooling_path.py
What it covers: builds a consumer with `Tooling paths:` on, then acts out agent work to check `evals/checks/tooling-path.sh` in tooling and full modes (#221). Time: 10.5 s. Tests: 11 functions, 17 cases.

| test | what it protects | verdict | why |
|---|---|---|---|
| test_the_consumer_turns_the_tooling_path_on | consumer built with `Tooling paths: scripts/`, committed and tagged | cheapen | 4.4 s, almost all the module fixture `built` (copy tree, consumer.sh bug-path, sync). It repeats the bug-path build in test_evals_bug_path.py with one extra CLAUDE.md line. Share one session-scoped consumer in conftest and add the line in a cheap clone (git commit and tag -f, ~0.1 s). Saves ~4 s of the combined run (counted in the bug_path row too: total shared saving ~4 s, not 2 x) |
| test_tooling_passes_the_tooling_path | pass case (#221) | keep | 0.69 s |
| test_tooling_passes_when_the_agent_went_on_to_plan | tooling path accepts a plan | keep | 0.43 s |
| test_tooling_fails_an_intent_off_the_tooling_path (3 cases) | no Kind line, Kind in a comment, wrong branch | keep | 1.18 s, three distinct refusals |
| test_tooling_fails_an_intent_pr | tooling refuses an intent PR title | keep | 0.43 s |
| test_tooling_fails_a_spec | tooling refuses a spec | keep | 0.31 s |
| test_tooling_fails_product_code | tooling refuses app code | keep | 0.28 s |
| test_full_passes_a_plain_intent_pr | full-path pass case | keep | 0.46 s |
| test_full_fails_what_the_full_path_rules_out (3 cases) | full path refuses tooling marks or no title | keep | 1.45 s |
| test_full_fails_a_build_branch | full refuses a build branch | keep | 0.87 s |
| test_both_tasks_run_the_check_in_their_mode | task JSON wiring | keep | 0.0 s |

Savings if every recommendation here is taken: ~4 s (basis: first test's 4.4 s is mainly the fixture build; a shared session consumer leaves ~0.4 s for the tooling commit and clone; this overlaps with the bug_path saving, so the pair together saves ~4 s, not 6).

## tests/test_release_workflow.py
What it covers: release.yml cannot skip the full check and evals before tagging; a real release checks the trial matches the tagged commit. Time: not listed in file-times.txt (below the 0.05 s cutoff or not run separately; file is pure YAML and text reads). Tests: 3 functions, 3 cases.

| test | what it protects | verdict | why |
|---|---|---|---|
| test_there_is_no_input_to_skip_a_check | workflow inputs are only dry_run and trial | keep | Only guard on release.yml dispatch inputs; cites #200 |
| test_full_checks_then_evals_then_tag_and_only_a_dry_run_skips_them | step order and conditions of the release job | keep | Only test of the release gate (version and tag) |
| test_a_real_release_checks_the_trial_is_of_the_commit_it_tags | version step calls check-trial-sha.sh; skill example line names the SHA | unsure | The first half is a gate (keep). The `"(claude-sdlc 5df79ee)" in skill` and `"trial line starts:" in consumer-trial.sh` asserts pin prose in a skill and a script. tests/scripts/test_check_trial_sha.py and test_consumer_trial.py already exercise those scripts; settle by checking whether those two tests cover the trial line format. If they do, drop the last two asserts |

Savings if every recommendation here is taken: ~0 s (basis: file takes about 0 s).

## tests/test_review_dependabot.py
What it covers: the review workflow's "Note when the AI review can't run" step skips Dependabot PRs and says so once (#143). Time: 0.0 s. Tests: 3 functions, 4 cases.

| test | what it protects | verdict | why |
|---|---|---|---|
| test_a_dependabot_pr_is_skipped_and_says_so_once (2 cases) | skip output and one comment on `opened` only (#143) | keep | Bug/behaviour a user hits; fast, stub gh |
| test_a_persons_pr_is_not_skipped | person's PR is not skipped | keep | The opposite case; same stub |
| test_the_review_action_never_runs_for_dependabot_and_the_status_says_why | Review step condition and done-step env | keep | Wiring of the privileged step |

Savings if every recommendation here is taken: ~0 s (basis: file is 0.0 s).

## tests/test_review_done_step.py
What it covers: the review job's "Mark the review as done" step with stub scripts and a stub gh (#319, #157). Time: 0.2 s. Tests: 6 functions, 7 cases.

| test | what it protects | verdict | why |
|---|---|---|---|
| test_all_decided_is_green_and_success | success status when all decided (#319) | keep | Only test of the green path |
| test_waiting_on_a_person_fails_the_status_but_not_the_job | status failure, job green (#319) | keep | Cites #319 |
| test_a_descope_check_that_could_not_run_fails_both (2 cases) | descope exit 2 and 3 fail both | merge | The two codes go through one `else` branch in the step (check with `grep -n 'descopes-decided' .github/workflows/sdlc-claude-review.yml` before cutting); one case is enough. Saves 0.07 s, so it only reduces noise. Verdict merge: one case of rc, not both |
| test_no_summary_fails_both_and_says_why_on_the_run | no posted summary fails both, run page says why (#157) | keep | Cites #157 |
| test_a_review_that_never_started_says_so | never-started message (spellbound3d PR 245) | keep | Bug regression, cites the PR |
| test_unthreaded_findings_fail_both | unthreaded findings fail both | keep | Only test of that branch |

Savings if every recommendation here is taken: ~0.04 s (basis: half of the 0.07 s of test_a_descope_check...).

## tests/test_review_from_main.py
What it covers: ADR 0001 (#293): the review workflow runs main's copy on pull_request_target and never runs PR code; the transition workflow; the run-name contract between review, gate and scripts. Time: 0.1 s. Tests: 12 functions, 13 cases.

| test | what it protects | verdict | why |
|---|---|---|---|
| test_the_review_runs_mains_copy_and_names_what_it_reviews | trigger is pull_request_target, run-name form | keep | ADR 0001 security rule, YAML read |
| test_the_privileged_job_never_runs_the_prs_code (2 cases) | no step reads or runs PR code, fork guard | keep | Security gate; only test of it |
| test_the_prs_head_is_checked_out_as_data_only | PR head checkout is data only | keep | Security gate |
| test_the_ci_change_thread_comes_before_the_review_reads_the_threads | step order and never skipped | keep | Holds ADR step order; overlaps rules.md `review.ci-change-thread` (that row's holder is the next test) |
| test_both_prompts_point_the_review_at_pr | both prompts say changed files are under pr/ and the job owns the CI-change thread | keep | Holder of rule `review.ci-change-thread` in rules.md. Never cut |
| test_the_transition_runs_the_prs_copy_only_for_a_review_change | transition trigger, name, fork guard, no secrets | keep | ADR 0001 |
| test_the_transition_marks_the_crossing_pr_for_a_review_by_hand | transition posts a status and one comment | unsure | Needs `git show 4d840eb:...` from the repo's history. It fails on a shallow clone, and the old commit is the one input. CI presumably fetches full history. Settle by checking `fetch-depth` in the workflows. If shallow ever occurs, store the old workflow as a fixture file. The transition itself is ADR-1 migration code that may be removable after the crossing PR merged; ask Kieron whether the transition workflow is still wanted, then drop its tests together |
| test_the_transition_does_nothing_once_main_runs_on_pull_request_target | transition is a no-op after the crossing | unsure | Same: tied to the transition workflow's life |
| test_the_gate_reads_the_pr_and_reviewed_head_from_the_run_name | run-name contract: gate parses the PR and head SHA, rejects forks | keep | Gate behaviour CI hits |
| test_the_gate_takes_a_pull_request_target_run | gate `if` accepts a pull_request_target run | keep | Gate behaviour |
| test_every_reader_of_the_run_name_uses_its_one_form | three readers use the run-name form | keep | Contract; pure file reads |
| test_the_review_posts_with_the_jobs_token_not_the_claude_apps | uses the job token, no OIDC (claude-code-action#713) | keep | Regression, cites the upstream issue |

Savings if every recommendation here is taken: ~0.1 s (basis: file is 0.1 s; the two transition tests if the workflow goes).

## tests/test_rules_index.py
What it covers: the rules index in `.sdlc/docs/rules.md` and the `<!-- rule: id -->` markers agree, and every holder named in the index exists. Time: 0.1 s. Tests: 10 functions, 18 cases.

All of these are keep: CLAUDE.md names this file as what keeps rules.md and the markers in step (#201), and CI runs `make check` on it.

| test | what it protects | verdict | why |
|---|---|---|---|
| test_the_index_has_rows | the parser finds more than 100 rows | keep | #201: guards a table format change that would make every other test pass on nothing |
| test_ids_are_unique_and_well_formed | row ids unique and `x.y` form | keep | #201 |
| test_each_marker_appears_once | one home per rule | keep | #201 |
| test_every_marker_is_indexed_and_every_row_has_its_marker_in_its_home | markers and rows match, in the right file | keep | #201, the main one |
| test_markers_live_only_in_prompts | markers only in prompt files | keep | #201 |
| test_every_prompt_with_rules_is_a_section_of_the_index | index sections are real prompt files | keep | #201 |
| test_a_marker_is_never_inside_a_code_block | markers outside code blocks | keep | #201 |
| test_holder_check_tells_real_holders_from_missing_ones (9 cases) | the holder checker itself | keep | Tests the checker that test_every_holder_exists relies on. Each case is one holder kind or error; fast. A bad holder checker would let rules.md say "test: x" for a missing test |
| test_every_holder_exists | each hook/check/eval/test holder exists | keep | #201: this is what stops a rule's holder being deleted. Never cut |
| test_parse_index_reads_nothing_and_lists_and_rejects_a_bare_cell | the parser reads `nothing`, lists, rejects bare text | keep | Cheap test of the parser everything above reads |

Savings if every recommendation here is taken: ~0 s (basis: file is 0.1 s).

## tests/test_workflow_names.py
What it covers: no job's check-run name may equal a required or posted status context (#206). Time: 0.0 s. Tests: 7 functions, as many cases as there are workflows plus 6 (one per workflow in `.github/workflows`).

| test | what it protects | verdict | why |
|---|---|---|---|
| test_the_required_contexts_are_read | the parser reads `check`, `pr-title`, `claude-review` from bootstrap-github.sh | keep | #206: stops the other tests passing on an empty set |
| test_no_job_shares_a_name_with_a_required_or_posted_status (one per workflow) | no job clashes with a required context | keep | #206 regression, the main guard |
| test_every_check_run_name_is_unique_across_the_workflows | job names are unique | keep | #206 |
| test_it_catches_a_name_shared_between_workflows | the uniqueness helper finds a clash | merge | Tests the helper `all_check_run_names`, which test_every_check_run_name_is_unique_across_the_workflows already uses on real files. Could be dropped if that test were also given one fixture clash; keep if you want a self-test. Each costs 0.0 s |
| test_every_owner_exists | OWNERS entries are real jobs | keep | #206, stops a stale allow entry |
| test_the_after_review_check_answers_check_only_as_a_status | after-review job is not named `check` | keep | #206 regression |
| test_it_catches_the_206_clash | `clashes()` flags the v0.14.0 shape | merge | Overlaps test_no_job_shares... via the same `clashes` function; it is the self-test for it. Fine to merge with the one above into one `test_the_helpers_catch_a_clash` |

Savings if every recommendation here is taken: ~0 s (basis: file is 0.0 s).

## tests/conftest.py
Cost note: `_framework_template` is session-scoped (built once by copying the working tree, one git repo); `framework_snapshot` costs one `copytree` of that per test. Not used by any of the files above. The files above build their own consumers through `copy_working_tree` in a module-scoped `built` fixture (test_evals_bug_path.py and test_evals_tooling_path.py), plus `consumer.sh`. A shared session-scoped consumer in conftest (clone from it per test, as `clone_tree` already does) is the one change that would help here: ~4 s of the 21 s these files take.

