# Repository instructions

- Scope: offline research and demo-only validation; do not connect to live execution, place orders, request account secrets, automate deposits or enable live trading. Escalate any proposed change to this scope to the owner.
- Use original implementations, published strategy descriptions and appropriately licensed code. Do not copy closed-source vendor binaries, source code, branding or private data. Record source URLs, licenses, and assumptions before incorporating external code.
- Public repository: never commit account statements, personal details, broker credentials, tokens, machine-local paths, licensed market data, or sensitive research without explicit authorization. Use ignored local data/report directories.
- Prefer standard-library Python for the initial research core; maintain clear interfaces and deterministic tests. Avoid third-party dependencies until justified and pinned.
- Never present simulations as live results. Record data source, hash, period, timezone, price type, configuration, costs and execution model. Label illustrative/synthetic data conspicuously.
- Avoid look-ahead, data snooping, survivorship/selection bias, unrealistic costs, and optimization on held-out periods. Track failed tests and null results. Report drawdown on marked equity as well as closed balance, and identify any limitations.
- Tests must run via `python -m unittest discover -s tests -v`. Before submitting changes, run them and report exact results; use reviewable commits and PRs. Do not claim validation you have not performed.
