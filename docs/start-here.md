# Your first 15 minutes

You need Git, Docker with Compose, and for changes also Node 24 with `corepack enable`, and [uv](https://docs.astral.sh/uv/).

1. **Start it with recorded answers.** No model is downloaded, and three example requests answer in seconds.

   ```
   git clone https://github.com/venkat200709/pulli.git && cd pulli
   docker compose -f compose.yaml -f compose.recorded.yaml up --build --wait
   ```

2. **Look at a run.** Open <http://localhost:3000>, press **Open the Studio** and ask for `A private bucket for app logs, deleted after 90 days`. Other requests need the real model, so they stop with a message here.

3. **Change something.** The words of a control stand in `controls/mapping.yaml`. The page Controls shows them after `docker compose up --build api`.

4. **Run the tests that need nothing else.**

   ```
   cd apps/api && uv sync && uv run pytest -m "not sandbox and not solutions and not emulator and not database"
   cd ../web && pnpm install && pnpm check && pnpm test
   ```

5. **Read** [how it fits together](architecture.md), then the [decisions](decisions). `docs/STATUS.md` lists every command, and `docs/REVIEW.md` what is still weak.

## Send a change

Work on a short branch, with commits such as `feat: …` and `fix: …`. A pull request runs the tests for what it touches. Whoever changes a prompt, a pattern or the text of a control has to record the model's answers again, and the tests say how.
