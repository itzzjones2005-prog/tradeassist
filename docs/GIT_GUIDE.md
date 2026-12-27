# Git guide for this project

## What git does for you
Git keeps a history of every change to the project. Each saved point is a **commit**.
- If a change breaks something, you can see exactly what changed and go back.
- Every rule in the strategy spec can be traced to when and why it changed.
- Pushed to GitHub, the whole project has an off-machine backup.

## The three steps you'll use most
| Step | Command | What it does |
|---|---|---|
| 1. See what changed | `git status` | Lists new / changed files |
| 2. Choose what to save | `git add -A` | Stages all changes for the next commit |
| 3. Save a point | `git commit -m "message"` | Records the commit with a short description |

Other useful commands:
- `git log --oneline`: list of past commits
- `git diff`: exactly what changed since the last commit

Good commit messages say *what* and *why*, e.g. `Phase 1: add MT5 connector (read-only)`.

## Never commit secrets
Passwords, API keys and tokens (MT5 login, Telegram bot token) go in a file called `.env`. It's listed in `.gitignore`, so git never picks it up. `.env.example` shows which values are needed, without the values.

## Branches (from Phase 1 on)
- `main` always holds working, tested code.
- Each piece of work happens on its own branch, e.g. `phase1-data`, and is merged into `main` once its tests pass.
- This matches the roadmap rule: nothing moves forward until its exit gate passes.

## Backing up to GitHub (optional, recommended)
1. Sign in at github.com and create a **new private repository** named `tradeassist`. Leave "add README" unticked.
2. GitHub shows a URL like `https://github.com/<your-username>/tradeassist.git`.
3. In the project folder, run:
   ```powershell
   git remote add origin https://github.com/<your-username>/tradeassist.git
   git push -u origin main
   ```
4. After that, `git push` uploads new commits.

Keep the repository **private**: it holds your strategy.
