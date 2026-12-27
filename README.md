# Trading assistant

A trading assistant for MT5 (Deriv): technical and fundamental analysis that produces graded signals alongside your own, and later executes trades with hard risk limits.

- **Strategy rules:** [docs/STRATEGY_SPEC.md](docs/STRATEGY_SPEC.md), signed off; the code must match it.
- **Build plan:** [docs/ROADMAP.md](docs/ROADMAP.md): phases with exit gates.
- **Book review:** [docs/BOOK_NOTES.md](docs/BOOK_NOTES.md)
- `prototype/` is the first quick scanner, kept for reference only. New code goes in `src/tradeassist/`.

## Setup (Windows, PowerShell)
```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
pytest
```
