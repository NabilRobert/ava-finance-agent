# Code rules that switch themselves off (D157)

Code answers a growing share of questions with no model: where the money went, plain
totals, the recipes, holdings, the saving tips (D125, D155, D156). Each kind of code answer
is one **code rule**. A rule that goes wrong too often switches itself off, and its
questions go to the model as they did before code answered them. The operator hears once,
and switches it back on by hand.

Nothing new is kept about anyone. The watch counts two signs that are already stored, a
failed check and a 👎, and keeps only numbers.

## The rules

`ava/metadata/code_rules.py: CodeRule` lists them. A question's rule is stored in
`request_routes.rule` beside its route; the model's answers store none.

| Rule | The answer | Off: the question goes to |
|---|---|---|
| `where_went` | "habis ke mana?": this month against last, by category | the model, never a plain total |
| `plain_question` | D125's plain total, count or list | the model, never a recipe |
| `recipe_total` … `recipe_average` | a recipe, by what it asks (total, count, biggest, last, list, compare, share, average) | the model |
| `recipe_follow_up` | the last turn's recipe with one part changed ("kalo bulan lalu?") | the model |
| `second_look` | a recipe found only after the second look ("berapa kpoi") | the model |
| `holdings` | a holdings answer by code | the model |
| `saving_tips` | "gimana biar hemat" (D156) | the agent, as before D156 |
| `complaint` | a complaint about Yosan, pointed to a report (D158) | what it was before: the plan reader in the chats, the plan line in Ask, else the model |
| `secrets`, `other_account`, `advice`, `off_topic` | the **guard rails**: fixed refusals | never off: they only alert |

The kind line has no rule of its own. Its message is stored as any off-topic refusal is,
rule `off_topic` included, so nothing shows it was sent (D156).

## The flow: a rule going wrong

```mermaid
flowchart LR
    A[Code answers] --> B[Watch counts the last 50]
    B -->|too many bad signs| C[Rule off, one alert]
    C --> D[Model answers instead]
```

1. **The answer.** `ava/ask/routes.py: answer_by_code` tries each code reader in turn. Each
   one checks its rule in `deps.rules_off` once it knows the question is its own, before it
   looks anything up (`recipes/answer.py: answer_where_went`, `answer_by_recipe`,
   `plain_answer.py: answer_plainly`, `holdings_answer.py: answer_holdings`, and
   `routes.py: _saving_tips`). If the rule is off it returns `RuleOff`, and `routes.py`
   stops there: the model answers. The next reader never tries, so "habis ke mana?" with
   `where_went` off gets no plain total.
2. **Which rules are off.** `ask/answer.py: _look_up_or_line_up` asks
   `ask/rule_switches.py: SwitchCache.rules_off`, which reads `code_rule_switches` at most
   once a minute per process. A failed read keeps the last state; with none, every rule is
   on. A rule switched off by hand stays off whatever `AVA_RULE_WATCH_ON` says.
3. **The rule is stored.** `metadata/writer.py: record_route` writes the route and
   `ask/code_rules.py: rule_of` (the reader's rule, or a guard rail's for a fixed refusal).
4. **The review.** With `AVA_RULE_WATCH_ON` set, `ask/models.py` builds a
   `ask/rule_watch.py: RuleWatch`. It reviews the rule in the background after each code
   answer is kept (`ask/answer.py: _answer_in_turn`) and after each 👎
   (`api/feedback.py: rate`). A failed review is logged and never touches the answer.
5. **The count.** `ask/rule_signs.py: signs_of` looks at the rule's last 50 answers since it
   was last switched on. `verdict_of` decides:
   - 3 failed checks from at least 2 people: off. From one person: one alert, and the rule
     stays on, since an answer repeats the person's own entry names (bug 255). Those names
     are left out of the grading as whole words, longest first (`graders.py:
     without_cited_names`, bug 264);
   - 5 👎 from at least 3 people: off. From fewer people: one alert, and the rule stays on;
   - a guard rail: an alert, never off.
6. **The change.** `rule_watch.py: review_rule` writes it as one upsert that returns a row
   only if it changed one, so two processes reviewing at once send one alert. It changes the
   row only in the count its signs were read in, so an `ava rules on` that lands meanwhile holds. The alert
   (`change_text`) holds the rule and the counts only, in English, and says the daily budget
   cap still holds.
7. **Back on.** `ava rules on <rule>` (`rules_cli.py`, `rule_switches.py: switch_by_hand`)
   switches it on and starts a new count: only answers from then are counted.

## The operator's commands

```
ava rules                 # every rule: on or off, who changed it, and the counts then
ava rules off RULE        # switch a code answer off by hand
ava rules on RULE         # switch it back on; the count starts again
```

`ava rules off` refuses a guard rail, and the table refuses one too (a CHECK).
