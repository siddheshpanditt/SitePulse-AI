# Contributing to SitePulse AI

Contributions focused on observability, ML anomaly accuracy, OpenTelemetry instrumentation, security hardening, and UI polish are welcome.

## Development Workflow

1. Fork and clone the repository:
   ```bash
   git clone https://github.com/siddheshpanditt/SitePulse-AI.git
   cd SitePulse-AI
   python3 -m venv venv && source venv/bin/activate
   pip install -r requirements-dev.txt
   ```
2. Create a feature branch (`git checkout -b feat/your-feature`).
3. Ensure secrets or `.env` / runtime `*.json` files are **never** staged.
4. Add unit/integration coverage inside `tests/` for all new endpoints or engines.
5. Verify tests pass cleanly before pushing:
   ```bash
   pytest -v
   ```
6. Open a Pull Request referencing related architecture or API docs updates.
