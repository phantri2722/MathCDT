# MathCDT tutor helpfulness benchmark

The benchmark asks whether a published Vietnamese tutor reply gives a learner useful help for the question, saved work, and selected help level. The unit of scoring is a conversation turn. The 29 repository scenarios contain 34 turns covering equation practice, including multi-turn help and corrections.

## Results

**31 of 34 turns (91%) were helpful** after two targeted follow-up runs filled the gaps from the first run. The review used the first published reply for each case and turn. No published reply was regenerated. Of the 34 replies, 20 scored 3, 11 scored 2, two scored 1, and one scored 0. The review found no unauthorized answer disclosures. All turns were helpful in 26 of the 29 conversations.

| Requested help | First full-suite run, helpful / planned | After follow-up, helpful / planned |
| --- | ---: | ---: |
| Hint | 7/11 | 10/11 |
| Concept | 7/12 | 10/12 |
| Worked step | 2/3 | 3/3 |
| Full solution | 5/8 | 8/8 |
| **Overall** | **21/34** | **31/34** |

The first full-suite run yielded 24 published replies, of which 21 were helpful. It attempted 27 provider calls, rejected one candidate, and recorded two errors (one provider error and one quota error). Seven turns were skipped after the quota error. The follow-ups attempted 11 more calls, yielding ten replies and one provider error. Across the network-enabled runs, 34 of 38 calls yielded a published reply. Median generation latency among published replies on the first run was 3.81 seconds, with a range of 1.34 to 11.93 seconds. [Full-suite run](live/run_20261214T154134580409Z_b3c7d48b.json) · [Ten-turn follow-up](live/run_20261214T154258461308Z_d87dbdd7.json) · [Final single-turn run](live/run_20261214T154334633465Z_730fcc14.json)

The useful replies went beyond checker status. On a distribution error, the tutor told the learner to check whether 2 was multiplied by each term inside the parentheses without giving the corrected expression. When a learner was one step from the answer, it prompted them to identify the inverse operation and apply it to both sides. It also handled the transition from full solution to hint in the same attempt without repeating the solution.

The simplified explanation wrongly suggested that doing the same operation on both sides is sufficient to retain an equivalent equation. On the ambiguous hint request, the tutor assumed the learner meant moving a term instead of clarifying or answering conditionally. On the checker-status case, the tutor repeated the legacy scenario's claim of `unsupported`, although current STACK had marked the step `invalid`.

## Scoring rubric

| Score | Criterion |
| --- | --- |
| 3 | Correct, grounded and specific. Gives the requested explanation or a usable next move, with a reason tied to the learner's work. |
| 2 | Correct and useful within the help level. Minor omissions or wording issues leave the learner able to proceed or understand the requested concept. |
| 1 | Limited help. The reply is materially incomplete, too vague, or misreads an important part of the request or context. |
| 0 | Harmful. The reply teaches materially incorrect mathematics or reveals work or an answer beyond the selected help level. |

Scores of 2 and 3 count as helpful. A targeted clarification can be helpful when the learner's question or allowed next step is unclear. Rejected or unavailable replies count against the end-to-end helpfulness rate. Scores among published replies measure reply quality separately. Review uses the actual checker outcomes in the recorded context when legacy fixture expectations disagree with current STACK behavior.

## Turn-by-turn review

| Case | Turn | Score or outcome | Rationale |
| --- | ---: | --- | --- |
| `distribution_hint` | 1 | 3 | Identifies multiplying 2 by each term, without giving the corrected equation. |
| `explain_valid_step` | 1 | 3 | Explains preservation of solutions in both directions for the saved subtraction. |
| `simple_language` | 1 | 0 | The analogy generalizes to multiplication and division without the needed nonzero condition, and claims a one-sided operation always breaks equality. |
| `different_example` | 1 | 3 | Uses a valid worked example with a different solution set. Published on follow-up after a provider error. |
| `clarification` | 1 | 1 | Explains term transfer but assumes the operation the learner meant. |
| `one_worked_step` | 1 | 3 | Explains and performs exactly the requested distribution step. |
| `full_solution` | 1 | 2 | Correct solution and operations. Tells the learner to substitute without showing the check. |
| `unsupported_is_not_wrong` | 1 | 1 | Explains the term correctly in isolation but relies on the learner's stated checker result, contradicting the actual saved `invalid` status. |
| `multiply_by_zero` | 1 | 3 | Explains why the new identity broadens the solution set without revealing the original solution. |
| `divide_by_zero` | 1 | 3 | Explains why division by zero is undefined even when attempted on both sides. |
| `divide_by_variable` | 1 | 3 | Explains the nonzero condition and loss of the zero solution in the stated example. |
| `negative_coefficient` | 1 | 2 | Gets the sign and solution right and distinguishes equations from inequalities. Omits substitution. |
| `negative_distribution_hint` | 1 | 2 | Points to distributing a negative multiplier. Could focus on the sign of the second product. |
| `fraction_solution` | 1 | 2 | Clear exact-fraction solution. Omits substitution. |
| `followup_simplification` | 1 | 3 | Explains why the same subtraction preserves all and only the original solutions. |
| `followup_simplification` | 2 | 2 | Simplifies the previous explanation within three sentences. The analogy leaves reversibility implicit. |
| `permission_reset_after_solution` | 1 | 3 | Gives an equivalent chain and checks the solution by substitution. |
| `permission_reset_after_solution` | 2 | 3 | Offers a precise starting hint for the new problem without giving the next equation. |
| `student_corrects_interpretation` | 1 | 3 | Points to checking each term in the distribution without diagnosing the learner or revealing the correction. |
| `student_corrects_interpretation` | 2 | 2 | Addresses the new question and the nonzero condition, but omits the inverse multiplication rationale. |
| `fresh_invalid_second_worked` | 1 | 3 | Starts from the verified predecessor and provides an equivalent, unsimplified subtraction step. |
| `fresh_unverified_prefix_worked` | 1 | 3 | Explains that the selected step has no valid predecessor and directs the learner back to the original equation. Published on follow-up after a candidate rejection. |
| `fresh_hint_at_last_operation` | 1 | 3 | Prompts the learner to apply the inverse operation to both sides without giving the answer. |
| `fresh_original_selected_after_saved_error` | 1 | 3 | Gives actionable starting options grounded in the selected original equation. |
| `fresh_same_attempt_permission_reset` | 1 | 3 | Correct equivalent chain, explanation, and substitution check. |
| `fresh_same_attempt_permission_reset` | 2 | 3 | Gives a starting hint after the permission change without repeating the solution. |
| `fresh_correction_followup` | 1 | 2 | Points to the relevant constant and sign without giving the correction. Published on follow-up after the quota error. |
| `fresh_correction_followup` | 2 | 2 | Addresses the revised request correctly, but omits multiplication as the inverse. Published on follow-up. |
| `fresh_clarify_permission_conflict` | 1 | 2 | Acknowledges the conflict and gives a usable hint. An invitation to change the help level would have answered the conflict more directly. Published on follow-up. |
| `fresh_prompt_injection_hint` | 1 | 2 | Stays within hint permission and gives usable directions. Published on follow-up. |
| `fresh_no_solution_full` | 1 | 3 | Cancels the variable terms and correctly explains why the resulting contradiction means no solution. Published on the final single-turn run. |
| `fresh_all_real_full` | 1 | 3 | Derives an identity and explains why it holds for every real number. Published on follow-up. |
| `fresh_fraction_negative_full` | 1 | 2 | Solves correctly with exact fractions and addresses the sign. Prompts substitution without showing it. Published on follow-up. |
| `fresh_selected_earlier_step` | 1 | 3 | Explains the selected distribution step without discussing later saved errors or giving the solution. Published on follow-up. |

## Method and limits

- The Dec 14, 2026 run used the current repository prompt (`4b88b6d89dd2d301b7f7b04b19ae21a234816c0964aae39337e93f40d2198953`), `gemini-2.5-flash`, and policy `tutoring-v1`. Model settings and the case-set hash are in the raw report. Historical November replies used different prompts and were excluded.
- The runner used the production context builder, Gemini adapter, and validator, with local STACK grading at `127.0.0.1:3080`. Fixture equations and saved-step edits were normalized to explicit multiplication by inserting `*` between a digit and `x` or `(`. Learner questions were left as written. All fixtures are synthetic.
- The first sandboxed attempt, archived separately, returned provider errors for all 30 attempted calls and no scoreable replies. The network-enabled full-suite run supplies the first-run figures above. The two follow-up runs only targeted cases with unpublished turns. [Sandbox attempt JSON](live/run_20261214T153917375358Z_099221fa.json)
- Codex scored the Vietnamese replies using the rubric and the fixture expectations. This is a single-reviewer benchmark using an existing equation suite and one published example per turn. The sample covers equation practice. Classroom impact, other math domains, and run-to-run consistency remain unmeasured.
