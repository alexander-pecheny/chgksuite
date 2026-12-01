# Notes for agents

Keep main clean. If `uvx ruff format` changes code that your PR does not touch, or a test fails on main as well as on your branch, leave it out of your PR. Then open a separate follow-up PR that fixes the formatting or the test.

If you're an outside contributor rather than a maintainer, work from a fork:

- `origin` is your fork, `upstream` is `https://code.pecheny.me/pecheny/chgksuite.git`.
- Start each independent change from the current `upstream/main` on its own branch with a descriptive name (for example, `question-form` or `filebreak`, without tool prefixes like `codex/`).
- Push the branch to `origin` and open the PR against `upstream/main`. Keep unrelated changes in separate branches and PRs.
