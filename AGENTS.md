# Repository Guidelines

## Project Structure & Module Organization
`blockclaw/` contains the library code. Keep chain clients in `blockclaw/chains/`, wallet implementations in `blockclaw/wallet/`, x402 payment logic in `blockclaw/x402/`, framework adapters in `blockclaw/adapters/`, and user-facing orchestration in `blockclaw/tools/` and `blockclaw/agent/`. Shared config and types live in `blockclaw/config.py` and `blockclaw/types.py`. Tests mirror the package layout under `tests/` (for example, `tests/test_x402/` and `tests/test_tools/`). Use `main.py` for the standalone agent entry point and `scripts/test_devnet.py` only for manual Solana devnet smoke checks.

## Build, Test, and Development Commands
Create an isolated environment, then install editable dependencies:
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[all,dev]"
```
Run the full test suite with `pytest`. Target a subsystem with commands like `pytest tests/test_x402/test_e2e.py` while iterating. Use `ruff check .` before opening a PR to catch import order, naming, and style issues. Start the standalone agent locally with `python3 main.py`. For live devnet verification, copy `.env.example` to `.env` and run `python3 scripts/test_devnet.py`.

## Coding Style & Naming Conventions
Follow the existing Python style: 4-space indentation, explicit type hints, concise docstrings, and small focused classes. Ruff enforces a 100-character line length and rules from `E`, `F`, `I`, `N`, `W`, and `UP`; write code that passes without relying on broad ignores. Use `snake_case` for functions, modules, and tests, `PascalCase` for classes, and keep tool names aligned with the `blockclaw_*` prefix already used in `blockclaw/tools/definitions.py`.

## Testing Guidelines
Add both unit tests and integration coverage for new behavior. Place tests in the matching domain folder and name files `test_<feature>.py`. Prefer isolated fixtures, `pytest.mark.asyncio` for async paths, and mocks/fakes for external RPC or payment flows. A feature touching x402, wallets, or chain execution should usually include at least one end-to-end style test that exercises the public API.

## Commit & Pull Request Guidelines
Recent history favors short English subjects such as `add x402 server feature` or `Update README.md`. Keep commits scoped to one change, use imperative phrasing, and avoid mixing refactors with behavior changes. PRs should explain the affected module, list the commands you ran (`pytest`, `ruff check .`), note any `.env` or dependency changes, and include sample request/response output when user-facing agent behavior changes.

## Security & Configuration Tips
Never commit real API keys or private keys. Treat `.env.example` as the source of supported settings, and document new environment variables there when adding providers, chains, or network-specific behavior.
