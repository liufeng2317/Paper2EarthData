# Checklist for the domain experts

An evaluator, as generated and reviewed, is checked by people before it scores products. The failures below are those found in generated evaluators (Supplementary Note 4 of the paper).

- [ ] A criterion rejects every real product (run `paper2earthdata evaluator test` on a product known to be right).
- [ ] A threshold is set at the value measured on one product instead of derived from the article, the task or the reference.
- [ ] Class labels or names are required in the evaluator's own wording rather than the article's or the task's.
- [ ] The file reader drops missing-value masks, reads columns by position or fails on another valid encoding.
- [ ] A criterion added or tightened by the review rejects a correct reading of the article.
- [ ] Author level rests on a reference that does not suit the task's inputs, or the independent reference is too sparse to reject a strongly perturbed product (test C3).
- [ ] The report shows reference values to the agent.
- [ ] The tests C1-C5 pass on the base product, including the same data written differently (C4).
