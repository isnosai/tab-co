# Adversarial review protocol

*Applies to every task, rubric, reference computation, tooling change and methodology document, before merge. Spanish-speaking reviewers: the checklists below are the ones in `docs/protocolo-de-revision.es.md` §4, plus the attacks listed here.*

The two-expert gate (`docs/protocolo-de-revision.es.md`) decides whether a task may be **trusted**. Adversarial review comes first and has a different job: to find what is **wrong** while it is still cheap to fix. Reviewers are told to break the artefact, not to approve it.

## 1. Who attacks what

| Reviewer | Applies to | Sees | Attacks |
|---|---|---|---|
| **Domain red team — accounting** | every task | everything: documents, `task.json`, metadata, `reference/compute.py` | Re-derives every figure **independently** (own script, without reading `compute.py` first); checks every treatment against the framework and the company's policies; looks for internal inconsistencies between documents (a balance that does not roll forward, a total that does not foot, a date that falls on the wrong weekday) |
| **Domain red team — tax** | tasks with a tax element | same | Opens every cited article on the official text and checks the wording supports the criterion; checks rates, UVT, periods and deadlines at the normative cutoff; looks for reforms or decrees in force at the cutoff that change the answer |
| **Benchmark red team** | every task | same | LAB format compatibility; judge self-containment (can a judge that never sees the documents apply this criterion?); atomicity; padding; knife-edges; leakage of the answer into the instructions or documents; criteria a bad deliverable could pass by keyword-stuffing |
| **Blind solver** | every task | **only** `documents/` and the instructions, like the agent | Solves the task under the harness's conditions (no network). Its deliverables are then graded against the rubric by the maintainer. A good deliverable that fails a criterion means the criterion is wrong; a criterion that passes a deliverable which missed the issue means the criterion is too loose |
| **Code red team** | tooling diffs | the diff and the tests | Correctness bugs, gate bypasses, reproducibility of the document build, tests that cannot fail |
| **Docs red team** | methodology and protocols | the documents and the code they describe | Claims the code does not implement, claims with no source, contradictions between the English and Spanish versions |

The domain red team and the blind solver must not be the author. AI reviewers are acceptable for adversarial rounds (they are cheap and tireless) but never count towards the two-expert gate.

## 2. What every domain reviewer must try

1. **Re-derive the key figures** from the documents with their own code, then compare with the rubric. Report every difference, however small.
2. **Find a second defensible treatment** for each planted issue. If one exists and the rubric rejects it, that is a finding.
3. **Check the documents against each other**: opening balance = prior closing balance; statement running balance; ledger totals; invoice arithmetic (base × rate = tax); NIT check digits; dates and weekdays; that the people and accounts named in e-mails exist in the other files.
4. **Check that every "wrong answer" in a `FALLA si` clause is actually wrong**, and that the expected answer is not knife-edge. `tests/test_reference_computations.py` cannot see two slips, so check them by hand: a correct figure or account named as a FALLA example ("FALLA si la lleva a la 28050501", the right account), and a date, voucher or cheque number swapped for another one that also exists in the documents (FV-2209 for FV-2229).
5. **Check every cited source** (URL opens, article number and wording match, in force at the cutoff).
6. **Look for unplanted issues**: something in the record a good contador would flag that the rubric ignores. Either the rubric adds it or the documents remove it.
7. **Look for leaks**: an instruction, a file name or a comment that gives away the answer.

## 3. Severity

| Severity | Meaning | Merge? |
|---|---|---|
| `blocker` | The answer key is wrong, a correct deliverable would fail, a cited rule does not say what the criterion claims, or real data leaked | No |
| `major` | A defensible alternative is rejected, a criterion is not self-contained or not atomic, a document inconsistency a careful agent would trip on, a knife-edge | No |
| `minor` | Wording, a tolerance that is tighter than needed, a missing typical error in a `FALLA si` | Yes, if logged |
| `note` | Observation, idea for a future scenario | Yes |

## 4. The loop

```
round N:  author fixes → domain + benchmark red teams + blind solver run in parallel
          → maintainer renders the solver's .xlsx exactly as tabco.grade shows them to the judge (tabco-render-check)
            and grades the blind solver's deliverables against the rubric
          → every finding gets a resolution: fixed (how), rejected (why), deferred (to whom)
          → log written to reviews/adversarial/<date>-<scope>-rN.md
          → any open blocker or major? → round N+1 on the changed artefacts
```

A rejected finding needs a reason a contador could check; "the rubric is fine" is not a reason. A finding that recurs across tasks becomes an authoring rule (`docs/guia-de-autoria.es.md`), a validator check or a test, so that it cannot recur silently.

The round log has this shape:

```markdown
# <scope> — adversarial round N (<date>)

Reviewers: <role, model or handle>, …
Artefacts at: <commit or "pre-commit">

| ID | Severity | Reviewer | Finding | Resolution |
|---|---|---|---|---|
| R1-01 | blocker | accounting | … | fixed: … |

## Blind solver results
<criterion-by-criterion grade of the solver's deliverables, and what each failure says about the rubric>

## Open items
```

## 5. Exit criteria

A task leaves adversarial review (and may move to `in_review`) when:

- the latest round has **no open blocker or major** finding;
- a blind solver's deliverable that handles every planted issue correctly **passes every criterion** when graded against the rubric;
- `tabco-validate`, `pytest` (including the reference computation) and `tabco-build-docs --check` pass.
