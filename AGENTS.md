# Notes for agents

Keep main clean. If `uvx ruff format` changes code that your PR does not touch, or a test fails on main as well as on your branch, leave it out of your PR. Then open a separate follow-up PR that fixes the formatting or the test.

Use descriptive branch names without the `codex/` prefix (for example, `question-form` or `filebreak`).

For fork contributions, `origin` is the contributor's fork and `upstream` is `https://code.pecheny.me/pecheny/chgksuite.git`. Start each independent PR from the current `upstream/main`, push its topic branch to `origin`, and target `upstream/main`. Keep unrelated existing changes in their own branches.
