## NGD-___ <title>

**What and why**
<!-- one or two sentences; link the Jira story -->

**How I tested it**
- [ ] `make check` (ruff, mypy, bandit, detect-secrets)
- [ ] `make test`
- [ ] Manually: <!-- console / MCP Inspector / ingest command -->

**Eval** (required when retrieval, prompts or the graph change)
- Prediction, written before running: <!-- "hybrid should lift identifier hit@5 because BM25 matches ISRE113 exactly" -->
- Result: pass rate __ % (gate __ %), hit@5 __, cost $__ (`python run_stages.py --stage ___ --judge none|luna`)

**Checklist**
- [ ] The branch and this title carry the Jira key
- [ ] No `.env`, `chroma/`, `build/` or `*.docling.json`
- [ ] ADR, README or REPORT updated if a decision or behaviour changed
- [ ] Copilot-introduced bug found? Label the Jira issue `copilot-bug` and describe it here
