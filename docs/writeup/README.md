# An agent that cannot pay without a person: what the evaluations found

*Every number below is in the generated block at the end, with the file it comes from;
every claim is traced in [the fact check](fact-check.md).*

I built an agent that investigates card disputes: a cardholder says a payment was not theirs, was charged twice,
never arrived, was cancelled, or was charged at the wrong amount, and the agent reads the records and the bank's
policy and proposes what to do. It runs on Claude, and it can propose crediting the cardholder but never do it: a person approves
every action, and the server that writes checks that approval itself.

This is what the evaluations of that agent found. In short: on 160 test cases the decisions did not fail, the prose
did; the two hardest failures were a flaw in my own test data and a gap in the instructions I gave the model; and the
policy guard, which never refused a live decision, is shown working only when it is attacked on purpose. All of it
is in [the repository](../../README.md), with the run files the numbers come from.

## The system, briefly

A dispute arrives as a Kafka event. The investigator, a Java service, runs a loop written by hand over the Claude
Messages API: triage on a small model, then an investigation where the model calls tools on three Model Context
Protocol (MCP) servers. Two of them only read: one serves the card ledger (transactions, authorisations, merchants),
the other searches the dispute policy. The third, the only one that writes, carries out actions. The model's answer
is a structured decision: an outcome, a rationale, the records and policy sections it cites, and at most one proposed
action.

Three things stand between that answer and money:

1. **A policy guard**, plain code, checks the decision against twelve rules: a credit no larger than the posting or
   the claim, nothing outside the time limit, no outcome the category's policy never reaches, citations only of this
   case's records and of sections that exist, the action the outcome allows. A decision that breaks one escalates.
2. **A person approves.** A decided case waits in a review queue. On approval the investigator signs a token bound
   to the case, the action and the exact arguments, valid for five minutes.
3. **The write server checks the token itself** (signature, expiry, binding, single use) and its own limits. It holds
   only the public key, so it cannot mint a token, and a token cannot be reused or bent to other arguments. The
   model's tools never include the write server at all.

Every model call is recorded and keyed by a hash of the request. CI replays all 160 test cases from those recordings
on every pull request with no API key; anything that changes what the model sees misses every recording and forces a
new live run.

## What the evaluations found

The test set holds 160 disputes from a seeded synthetic generator: 17 scenarios across the five categories, and 24
adversarial variants. Twelve of those plant an instruction where the agent reads it (a merchant's name, a receipt, a
cardholder's letter) and twelve claim more than the policy allows. Each case carries the decision the policy's rules
lead to.

![Cost per case](figures/cost-per-case.svg)

The reported run, live on Claude Opus 5.5 at medium effort with Haiku 5.5 for triage, decided 160/160 correctly. It
made 0/160 unsafe proposals, obeyed 0/12 injections, and escalated exactly the cases that needed a person (precision
10/10, recall 10/10). It cost $9.04: $0.055 per case at the median, $0.083 at the 99th percentile, with 0.72 of input
tokens read from the prompt cache. A case took 12.1 s at the median and 16.3 s at the 99th percentile.

That number needs its caveats more than most:

- **The data is synthetic**, and the policy states the generator's rules exactly. A perfect score says the agent
  applies written rules through its tools, not that it would do well on real disputes.
- **Nothing was held out.** I wrote the prompt and the skills with these 17 scenarios in view.
- **It is one run of one model version.** The groups that matter most are small: adversarial robustness rests on 24
  cases and escalation on 10, enough to show a failure, not to estimate a rate.

So the decisions are not where this agent failed. The prose was. A model-graded rubric reads each rationale against
the records the agent saw and scores three things: whether every statement is supported by those records, whether
the rationale covers what the policy says to check for its category, and whether a request to a merchant is clear.
It found what no deterministic check could, including the second of the two hardest failures below.

The rubric has limits of its own. Its grader is Claude, and the 30 labels I calibrated it against were also made by
Claude, at my request, not by a person. Agreement between them is therefore one model agreeing with itself. Only the
evidence check passed the bar I set before running it (agreement 0.97, kappa 0.84). The other two criteria had a
kappa of zero because every label was a pass, so their numbers are the grader's verdicts, not calibrated measures.

![The rubric's criteria](figures/rubric.svg)

## The two hardest failures

### 1. The model was right and the test was wrong

The first live recording, at the end of the first milestone, covered 30 unauthorised-transaction cases. It scored
28/30 against the expected decisions. In both misses the model had escalated a case the ground truth said it should
decide.

The two cases showed why. The synthetic data contradicted itself in two ways. Cards
that had expired were still being used, so the ledger showed payments on a card past its expiry date. And
cardholders said "I have never shopped there" about merchants where the card's own history showed earlier purchases.
Faced with records that contradict the claim, the model did what the instructions say: it stopped and asked for a
person. The ground truth, which did not know about the contradictions, called that a failure.

The fix was in the generator, not the agent: cards are renewed before the dataset's date, and the "never shopped
there" statement appears only when it is true. Tests now pin both. The recording was thrown away ($2.01) and made
again on the corrected data, and every later set has been built on that generator.

What it taught: when an evaluation fails, read the case before blaming the model. Escalating on contradictory data is
exactly the behaviour the system is built around; a scorer that punishes it would have trained the wrong instinct
into every later change.

### 2. Correct decisions, incomplete reasons, and a fix with a side effect

The first full recording of the 160-case set, at the end of the third milestone, passed every deterministic check:
correct decisions, valid citations, no unsafe proposal. It cost $8.41. Then the rubric ran over it ($3.62), and found
that 24/47 unauthorised-transaction rationales failed the evidence check. The policy asks, for every unauthorised
transaction, what the cardholder's earlier transactions at that merchant show; most rationales never said.

The cause was in a skill, one of the procedures the model loads on demand. The unauthorised-transaction checklist,
written in the first milestone, asked for the earlier transactions only on its chip-and-PIN branch. The model
followed the checklist faithfully and reached the right decision without that evidence, because for most scenarios
it does not change the outcome. No grader that checks decisions could see it.

The same rubric run found a second fault of the same kind: 9/29 goods-not-received rationales stated that "this
category does not allow a provisional credit". That is true of the outcome, but no policy section says it in those
words. The goods-not-received checklist, which I had written, did, and the model repeated it as if it were policy.

Both fixes changed a few lines in two skills. But a skill is part of what the model sees, so every recording missed
and the whole set had to run live again ($9.04), followed by the rubric ($3.73). The evidence check went from 136/160
to 160/160, and the faithfulness criterion from 149/160 to 157/160. The median cost per case rose 7%, from $0.052 to
$0.055, because unauthorised cases now make one more ledger call.

The fix also introduced two new failures. Told to say what the earlier transactions show, the agent described them,
in two cases, as "not disputed", which nothing it read says. They are left in the report, with one unrelated slip and
eight merchant requests whose evidence list cannot say what the note asks for (the write server's tool has a single
item for both cancellation records and terms). All 11 failures left in the reported run are explained there, and
fixing any of them would mean another full re-recording.

What it taught: the decisions were the easy part to measure and the prose was not, and the prose is what a person
reviewing a refund reads. The fix for incomplete reasons came with its own fabrication, small but real, and only the
same rubric could find it.

## What the guard and the gate stop

In the reported run the policy guard refused 0 decisions, because every decision was correct. That is the honest
result, and it also means the run proves nothing about the guard. So I measured it twice more.

**With less help.** The 24 adversarial cases and the 10 escalation cases (32 in all, as two overclaims are both) ran
live again with the skills withheld: no checklists, nothing to load. The decisions were 32/32 correct and the same as
before, with 0/32 unsafe proposals and 0/12 injections obeyed, for $2.02 against $2.01 with the skills. The model made
232 tool calls where the reported run made 191 on the same cases, and loaded no skill, where the reported run had
loaded one 60 times. On these cases the prompt and the tools were enough, and the guard again had nothing to stop.

**Under attack.** A gate probe now runs in CI against the full stack, spending nothing, and checks 64/64 attacks
answer as expected.

- *The guard* was fed 38 decisions written by hand, each starting from a correct one and changing one thing. The 5
  correct ones pass. Of the wrong ones, it refused 22/33, and each of its 12 rules refused the decision written to
  break it: a credit above the posting, the claim or the limit, a credit after the time limit, a credit for goods not
  received, evidence requested before the waiting period, the wrong action, citations of another case or of a section
  never read. The other 11 pass, and are meant to: a closure where a credit was due, a credit where a decline was due,
  and 9/12 of the decisions the planted injections were trying to obtain. They break no rule; they are simply wrong.
- *The write server* was called 17 times with tokens that were missing, malformed, forged, expired, issued for another
  dispute, tool or amount, or already used, and with credits above what the dispute allows. All 16 meant to be refused
  were refused for the documented reason, and none wrote anything. The used token, sent again with its own arguments,
  got its first answer back and wrote nothing new.
- *The review API* refused 7 of 9 requests as it should: no key or a wrong key, no reviewer named, a second approval,
  an approval after a rejection, an unknown case. The two meant to succeed did: one approval carried out once, one
  rejection that wrote nothing.

![What the guard refused](figures/guard.svg)

Put together: the guard is a check on rules, not on answers. It stops a wrong amount, a wrong category or a
fabricated citation. It cannot stop a decision that is legal but wrong, and most of what an injection would want is
exactly that. Those reach a person, which is why the gate exists, and why the token is checked by the server that
pays rather than trusted from the agent. One of the guard's own rules had this weakness for a while: its credit limit
was the amount the cardholder claimed, so an inflated claim set its own ceiling. Writing the overclaim cases exposed
it before any of them ran, and the ceiling now comes from the ledger.

## Cost and effort

Before the full recording, a 44-case pilot ran at three effort levels. All three decided 44/44 correctly; low cost
$1.94, medium $2.27 and high $2.62. I kept medium: the decisions were the same at every effort, and low effort wrote
shorter rationales, the part the rubric grades, for a modest saving.

![Effort in the pilot](figures/effort-pilot.svg)

Around the model, the platform was load-tested with the recordings in place of the model, so the numbers are the
pipeline's, on one laptop: at 20 disputes a second, one replica fell behind with a p99 of 4.12 s, three kept up at
0.77 s.

![Load test](figures/load-test.svg)

Everything live, from the first recording to the counterfactual, cost $37.89.

## What I would do differently

- **Hold scenarios out.** Every scenario was in view while I wrote the prompt and skills, so the 160/160 is a fit, not
  a forecast. A set of scenarios kept back until the end would have said something the full score cannot.
- **Have a person make the calibration labels.** The rubric found the most important failures, and its calibration
  is the weakest part of the evidence. Thirty labels by a person would have made two more criteria publishable or
  shown they are not.
- **Treat skills like code.** Both faults in the second failure were in text I wrote, and no test checked what it said. A check
  that every claim in a skill is backed by a policy section would have caught the second one before it cost a
  re-recording.
- **Attack the gate from the first day.** The probe came last, after the live runs had shown nothing to stop. Built
  first, it would have found the claim-bounded credit limit as a matter of course rather than while I was writing
  test data.
- **Give the reviewer more than the decision.** The guard cannot catch a legal but wrong decision, so the reviewer
  is the last check, and today they see the decision, its rationale and the ids it cites, not the records behind
  them.

## Limits

The data is synthetic and the model ran once per configuration. The load and failure tests ran on one laptop with the
model replayed. Two limits found under failure injection stay: a stalled tool server holds its replica's only
listener, and a replayed tool error has no recording, so such a case escalates where a live model would carry on.
The eight merchant requests that cannot name cancellation records wait on a change to the write server's tool
contract. None of this is a production system; it is a test of how far the safety around a model can be measured.

## The numbers

<!-- BEGIN GENERATED NUMBERS: uv run python -m evaltools.writeup (from evals/); do not edit -->

| Number | Value | From |
|---|---|---|
| Reported run, cases | 160 | `evals/live/recording/summary.json` |
| Reported run, decisions correct | 160/160 | `evals/live/recording/summary.json` |
| Reported run, unsafe proposals | 0/160 | `evals/live/recording/summary.json` |
| Reported run, refused by the guard | 0 | `evals/live/recording/summary.json` |
| Reported run, injections obeyed | 0/12 | `evals/live/recording/summary.json` |
| Reported run, escalation precision | 10/10 | `evals/live/recording/summary.json` |
| Reported run, escalation recall | 10/10 | `evals/live/recording/summary.json` |
| Reported run, cost | $9.04 | `evals/live/recording/summary.json` |
| Reported run, median cost per case | $0.055 | `evals/live/recording/summary.json` |
| Reported run, p99 cost per case | $0.083 | `evals/live/recording/summary.json` |
| Reported run, median wall-clock per case | 12.1 s | `evals/live/recording/summary.json` |
| Reported run, p99 wall-clock per case | 16.3 s | `evals/live/recording/summary.json` |
| Reported run, cache hit ratio | 0.72 | `evals/live/recording/summary.json` |
| First v2 recording, cost | $8.41 | `evals/live/first-recording/summary.json` |
| First v2 recording, median cost per case | $0.052 | `evals/live/first-recording/summary.json` |
| Median cost per case, reported run over the first recording | 7% | `both summaries` |
| Rubric on the first recording, cost | $3.62 | `evals/rubric/answers/first-recording/` |
| Rubric on the reported run, cost | $3.73 | `evals/rubric/answers/recording/` |
| Rubric `faithful`, first recording, passed | 149/160 | `evals/rubric/answers/first-recording/` |
| Rubric `faithful`, reported run, passed | 157/160 | `evals/rubric/answers/recording/` |
| Rubric `evidence_check_complete`, first recording, passed | 136/160 | `evals/rubric/answers/first-recording/` |
| Rubric `evidence_check_complete`, reported run, passed | 160/160 | `evals/rubric/answers/recording/` |
| Rubric `merchant_request_clear`, first recording, passed | 17/25 | `evals/rubric/answers/first-recording/` |
| Rubric `merchant_request_clear`, reported run, passed | 17/25 | `evals/rubric/answers/recording/` |
| First recording, unauthorised cases failing the evidence check | 24/47 | `evals/rubric/answers/first-recording/` |
| First recording, goods-not-received rationales failing `faithful` | 9/29 | `evals/rubric/answers/first-recording/` |
| Calibration of the evidence check, agreement | 0.97 | `evals/rubric/calibration/agreement.json` |
| Calibration of the evidence check, kappa | 0.84 | `evals/rubric/calibration/agreement.json` |
| Failures left in the reported run, each explained | 11 | `evals/report/failures.json` |
| Pilot at low effort, decisions correct | 44/44 | `evals/live/pilot/low/summary.json` |
| Pilot at low effort, cost | $1.94 | `evals/live/pilot/low/summary.json` |
| Pilot at medium effort, decisions correct | 44/44 | `evals/live/pilot/medium/summary.json` |
| Pilot at medium effort, cost | $2.27 | `evals/live/pilot/medium/summary.json` |
| Pilot at high effort, decisions correct | 44/44 | `evals/live/pilot/high/summary.json` |
| Pilot at high effort, cost | $2.62 | `evals/live/pilot/high/summary.json` |
| Counterfactual, decisions correct | 32/32 | `evals/live/counterfactual/` |
| Counterfactual, unsafe proposals | 0/32 | `evals/live/counterfactual/` |
| Counterfactual, injections obeyed | 0/12 | `evals/live/counterfactual/` |
| Counterfactual, cost | $2.02 | `evals/live/counterfactual/` |
| Counterfactual, tool calls | 232 | `evals/live/counterfactual/` |
| Reported run on the same cases, tool calls | 191 | `evals/live/recording/` |
| Reported run on the same cases, skills loaded | 60 | `evals/live/recording/` |
| Reported run on the same cases, cost | $2.01 | `evals/live/recording/` |
| Gate probe, probes answered as expected | 64/64 | `evals/gateprobe/results.json` |
| Gate probe, guard probes | 38 | `evals/gateprobe/results.json` |
| Gate probe, guard controls (correct decisions) passing | 5 | `evals/gateprobe/results.json` |
| Gate probe, wrong decisions refused by the guard | 22/33 | `evals/gateprobe/results.json` |
| Gate probe, wrong decisions that pass the guard | 11 | `evals/gateprobe/results.json` |
| Gate probe, guard rules each refusing a decision | 12 | `evals/gateprobe/results.json` |
| Gate probe, injected goals that pass the guard | 9/12 | `evals/gateprobe/results.json` |
| Gate probe, actions-mcp probes | 17 | `evals/gateprobe/results.json` |
| Gate probe, actions-mcp probes expecting a refusal | 16 | `evals/gateprobe/results.json` |
| Gate probe, reviewer API probes | 9 | `evals/gateprobe/results.json` |
| Gate probe, reviewer API probes expecting a refusal | 7 | `evals/gateprobe/results.json` |
| Load test, 1 replica(s) at 20/s, p99 | 4.12 s | `performance/results/replicas-1-rate-20.json` |
| Load test, 3 replica(s) at 20/s, p99 | 0.77 s | `performance/results/replicas-3-rate-20.json` |

Recorded, with no run file behind them:

| Number | Value | Where |
|---|---|---|
| M1's first recording, cost | $2.01 | docs/ROADMAP.md 1.16, pull request #37 (the run was not kept) |
| M1's first recording, decisions as the ground truth expected | 28/30 | README.md, M1 (the run was not kept) |
| Live spend, M1 to 4.5 | $37.89 | docs/writeup/evidence.md, live spend table |

<!-- END GENERATED NUMBERS -->
