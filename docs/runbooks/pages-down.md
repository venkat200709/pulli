# The pages do not answer

**What people notice.** The browser shows an error, or an empty page.

## Look

1. `docker compose ps web api` shows which of the two is not healthy.
2. `curl --include http://localhost:3000/api/live` asks the API through the web server. An answer with status 421 means that `PULLI_PUBLIC_URL` is not the address that people open.
3. `docker compose logs --tail 100 web api`.

## Do

- One of them is unhealthy: `docker compose restart web`, or `api`.
- Both are healthy, and people still see nothing: look at the proxy or tunnel in front of Pulli, and at its certificate.
- It began with a new version: `scripts/rollback.sh`.
