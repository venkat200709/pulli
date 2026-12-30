# The model does not answer

**What people notice.** New requests stop with a plain message. Checking your own Terraform, saved stacks, Live and downloads still work.

## Look

1. `docker compose ps ollama` and `docker compose logs --tail 50 ollama`.
2. `docker compose exec ollama ollama list` has to show the model named in `PULLI_MODEL`.
3. With a hosted model: `docker compose logs worker | grep model` shows its last answer. 401 is a wrong key, 429 a used-up limit.

## Do

- Ollama stopped: `docker compose up --detach ollama`.
- The model is missing: `docker compose up model` loads it again.
- The hosted model has reached its limit: wait until the limit starts again, or take out `PULLI_MODEL_HOST`, which brings back the local model. Do not raise a paid limit without asking who pays.

## Afterwards

People press **Continue** on a run that stopped. Its finished stages are kept.
