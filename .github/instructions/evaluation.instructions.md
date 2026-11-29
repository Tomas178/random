---
applyTo: "assistant/evaluation/**,run_stages.py,tests/test_rag.py,goldens.jsonl,eval_thresholds.yaml"
---

# Evaluation: what Copilot must not get wrong

- **Never write or generate golden cases.** The brief forbids model-written goldens. Help with tooling only.
- **The judge must differ from the generator.** Always pass `ResponsesJudge` explicitly to every DeepEval metric. A metric created without `model=` silently uses DeepEval's own default model, which costs money and may not differ.
- **Judge cheaply:** `gpt-6-luna` while iterating; `gpt-5-mini` only for the final five-row table, once. Tune on free retrieval hit@k first (`run_stages.py --compare-chunkers`).
- **Thresholds** live in `eval_thresholds.yaml` and are declared before the first judged run. Don't tune them to the results.
- **Results files:** `results/stage_<name>.jsonl` holds one `ResultRecord` per golden. The brief's required fields stay; extra fields are allowed.
- **Pages** in goldens are 1-based PDF pages (`scripts/page_of.py` converts printed pages). Run `scripts/validate_goldens.py` before any eval run.
- **The gate** fails below `gate_pass_rate`. Prove it with `EVAL_SABOTAGE=empty_context` and save the red output for REPORT.md.
