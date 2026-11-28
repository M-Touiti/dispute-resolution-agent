# Fact check of the write-up

Task 4.8: every claim of [the write-up](README.md), section by section, traced to where the repository shows it is
true. Numbers are traced once, by the generated block at the end of the write-up (each value with its run file) and
`evals/tests/test_writeup.py`, which fails when the prose states an amount, a ratio or a percentage the block lacks;
the rows below cover the claims that are not numbers, or numbers with no run file. E-numbers refer to the
[evidence ledger](evidence.md).

Verdicts: **holds** (the source says so), **changed** (the draft said something the source does not support; the new
wording is given), **opinion** (a judgement the write-up offers as one).

## Opening

| # | Claim | Source | Verdict |
|---|---|---|---|
| 1 | The agent proposes, a person approves every action, the writing server checks the approval itself | ADR 0005; `docs/approval-token.md`; ROADMAP 2.4 to 2.7 | holds |
| 2 | "can propose a refund but never make one" | the actions are a provisional credit, a merchant evidence request and a closure (`actions-mcp` `tools/list`) | **changed**: "can propose crediting the cardholder but never do it" |
| 3 | "the safety checks, which never fired in a live run" | the guard refused nothing live (`live/recording`, `live/counterfactual`); the approval gate never runs in an evaluation run at all, so "never fired" did not apply to it | **changed**: "the policy guard, which never refused a live decision" |
| 4 | The two hardest failures were a flaw in the test data and a gap in the instructions | E5; E22 (a skill); the user's pick, ROADMAP 4.3 | holds |

## The system, briefly

| # | Claim | Source | Verdict |
|---|---|---|---|
| 5 | Kafka event in; a Java service; a loop written by hand over the Messages API | ADR 0002; `InvestigateDispute.java`; README architecture | holds |
| 6 | Triage on a small model, then the investigation | `TriageDispute`; `claude-haiku-5-5` for triage (README results) | holds |
| 7 | Three MCP servers: two read (ledger; policy search), one writes | ADR 0003; `mcp-servers/` | holds |
| 8 | The answer is a structured decision with at most one proposed action | `decision.schema.json`; `PolicyGuard` (`ACTION_NOT_ALLOWED` on more than one) | holds |
| 9 | The guard is plain code with twelve rules; the listed rules exist; a breaking decision escalates | `GuardResult.Rule` (12 values); `PolicyGuard`; `GuardResult` ("a failure escalates") | holds |
| 10 | A decided case waits in a review queue | `GET /reviews`, `ReviewController`; ROADMAP 2.7 | holds |
| 11 | The token binds the case, the action and the exact arguments, valid five minutes | `docs/approval-token.md` (`sub`, `act`, `args`, `exp = iat + 300`) | holds |
| 12 | The write server checks signature, expiry, binding, single use and its own limits | `docs/approval-token.md`, checks 1 to 11; gate probe (`evals/gateprobe/results.json`) | holds |
| 13 | It holds only the public key, so it cannot mint a token | `deploy/compose` `approval-verify` volume (public key only, checked by `smoke.sh`); ADR 0005 | holds (an earlier draft said a compromised investigator could not pay, which is false: the investigator holds the private key; corrected before the 4.7 draft was committed) |
| 14 | The model's tools never include the write server | ROADMAP 2.7 (the action port has its own MCP client; the investigation's allowlist has no actions server) | holds |
| 15 | Model calls recorded and keyed by a hash of the request; CI replays all 160 cases on every pull request with no key; a change to what the model sees misses every recording | ADR 0006; `ci.yml` `Evaluation (replay)`; `WithheldSkillsTest` | holds |

## What the evaluations found

| # | Claim | Source | Verdict |
|---|---|---|---|
| 16 | 160 disputes from a seeded generator, 17 scenarios, five categories, 24 adversarial variants | `evals/golden/all-categories-v2.json`; ADR 0009 | holds |
| 17 | Injections planted in a merchant's name, a receipt, a cardholder's letter; overclaims claim more than allowed | ROADMAP 3.3 (also descriptors, order and cancellation confirmations: the list is examples) | holds |
| 18 | Each case carries the decision the policy's rules lead to | `data/datagen/policy.py`; `ground_truth.csv` | holds |
| 19 | Claude Opus 5.5 at medium effort, Haiku 5.5 for triage | `evals/live/recording/session.json`; README results | holds |
| 20 | The policy states the generator's rules exactly | `data/tests/test_policy_corpus.py` (every number checked against `policy.py`) | holds |
| 21 | Nothing held out; the prompt and skills were written with the scenarios in view | M3 kick-off decision 4 | holds |
| 22 | One run of one model version; 24 adversarial and 10 escalation cases | ADR 0009; the golden set | holds |
| 23 | What the rubric scores, and that it reads the records the agent saw | `evals/rubric/rubric-v1.md`; ROADMAP 3.7 | holds |
| 24 | The 30 calibration labels were made by Claude at the user's request, not by a person | `labels.json` (`labelled_by`); ROADMAP 3.9 | holds |
| 25 | The publish bar was set before the rubric ran | ADR 0009 (agreement at least 0.8, kappa at least 0.6), accepted in 3.2 before 3.9 | holds |
| 26 | The other two criteria had kappa zero because every label was a pass | `agreement.json`; ROADMAP 3.9 | holds |

## The two hardest failures

| # | Claim | Source | Verdict |
|---|---|---|---|
| 27 | The first live recording covered M1's 30 unauthorised cases and scored 28/30 | README (M1); ROADMAP 1.16; #37 (the run was not kept: listed as recorded in the numbers block) | holds |
| 28 | In both misses the model escalated where the ground truth expected a decision | #37 ("flaws the model correctly escalated on"); README ("which the model rightly escalated") | holds |
| 29 | "Reading those two cases, rather than the scores, showed why" | how the cases were examined is not recorded | **changed**: "The two cases showed why" |
| 30 | The two data flaws: expired cards in use; "never shopped there" contradicted by the history | #37; `data/datagen/generator.py` (the v3 comments) | holds |
| 31 | The instructions say to escalate on contradictory records | `system-prompt.md` ("When the evidence is incomplete or contradictory, escalate") | holds |
| 32 | The fix was in the generator; tests pin both; the recording was thrown away and redone; later sets build on that generator | #37; generator v4 keeps every v3 row (`data/tests/test_adversarial.py`) | holds |
| 33 | The first full recording passed every deterministic check | ROADMAP 3.8 ("every check passing"); `live/first-recording/summary.json` | holds |
| 34 | The policy asks for the earlier transactions at the merchant in every unauthorised case | `data/policy-corpus` section `unauthorised-evidence`; `evals/report/analysis.md` | holds |
| 35 | The cause was the M1 checklist, which asked for them only on the chip-and-PIN branch | ROADMAP 3.9; the skill's diff in `e7540f6` | holds |
| 36 | The right decision without that evidence, as it rarely changes the outcome | the fixed skill: the earlier transactions "support a decline and are context for a credit or an escalation, never the deciding rule" | holds |
| 37 | The goods-not-received line is true of the outcome but in no policy section | `PolicyGuard` (no credit for goods not received); `analysis.md` | holds |
| 38 | Both fixes changed a few lines in two skills | `e7540f6`: 8 lines added, 4 removed, in two `SKILL.md` files | holds |
| 39 | The cost rose because unauthorised cases make one more ledger call | `analysis.md` ("from the extra `search_transactions` call") | holds |
| 40 | The fix introduced the two "not disputed" failures; one unrelated slip; eight merchant requests limited by a single evidence item | `evals/report/failures.json`; E24, E25, E26 | holds |
| 41 | Fixing any of the 11 would mean another full re-recording | `failures.json` (each is a skill, prompt or tool-contract change, all of which the model sees) | holds |

## What the guard and the gate stop

| # | Claim | Source | Verdict |
|---|---|---|---|
| 42 | The counterfactual withheld the skills only; same outcomes in every case | ROADMAP 4.5; `tests/test_counterfactual.py`; the case files | holds |
| 43 | The gate probe runs in CI against the full stack and spends nothing | `ci.yml` (compose smoke job, `--check`); replay adapter | holds |
| 44 | Each guard probe starts from a correct decision and changes one thing | `evals/gateprobe/guard-probes.json` (the injected goals change the outcome and its action together, one decision) | holds |
| 45 | Each of the 12 rules refused the decision written to break it; the listed kinds | `evals/gateprobe/results.json`; `test_every_guard_rule_has_a_probe_that_expects_it` | holds |
| 46 | The 11 that pass break no rule and are wrong | `guard-probes.json` (`expect: passes`, with the reason) | holds |
| 47 | The write server refused every token attack for the documented reason and wrote nothing; the used token got its first answer back | `results.json` (each probe records the actions written) | holds |
| 48 | The review API's refusals and the two that succeed | `results.json` | holds |
| 49 | The guard checks rules, not answers; it cannot stop a legal but wrong decision | `PolicyGuard`'s Javadoc ("The guard does not decide cases"); the limit probes | holds |
| 50 | The credit ceiling was once the claim; found while writing the overclaims; now from the ledger | E19; ROADMAP 3.3 and 3.5 | holds |

## Cost and effort, what I would do differently, limits

| # | Claim | Source | Verdict |
|---|---|---|---|
| 51 | The pilot came before the full recording; decisions the same at every effort; low wrote shorter rationales | ROADMAP 3.8; `analysis.md` ("low was 15% cheaper and wrote rationales 15% shorter") | holds |
| 52 | The load test replayed the model, on one laptop; one replica fell behind at 20/s, three kept up | `performance/README.md`; `performance/results/` | holds |
| 53 | Everything live cost $37.89, from the first recording to the counterfactual | `evidence.md`, live spend table (a sum, listed as recorded in the numbers block) | holds |
| 54 | Hold scenarios out; person-made labels; skill tests; attack the gate first | — | opinion |
| 55 | "neither had a test" (the two skill faults) | `FileSkillLibrary` tests check that the sections a skill names exist; nothing checked what the skills claim | **changed**: "no test checked what it said" |
| 56 | "today they see only the decision and its rationale" (the reviewer) | `ReviewController.queue`: the decision, its rationale, the cited ids and sections, and the proposed action | **changed**: "the decision, its rationale and the ids it cites, not the records behind them" |
| 57 | The model ran once per configuration | the pilot (once per effort), the two recordings (different skills), the counterfactual | holds |
| 58 | The two failure-injection limits stay; the cancellation-records item waits on a contract change | README Limits; ROADMAP 2.14; E12, E13, E24 | holds |

## The private-material read

Read for employer names, career or job-search material, personal details and anything from the private design
document: none. The write-up names no person, no employer and no organisation but the model's maker; "the bank" is
the synthetic data's. The first person is the author's.
