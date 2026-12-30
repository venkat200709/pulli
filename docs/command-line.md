# The command line, and Pulli in an assistant

`pulli` does the same three things as the Studio, with the same pipeline.

| Command | What it does |
|---|---|
| `pulli gen "A private bucket for invoices" --to invoices` | Writes a new stack into an empty folder |
| `pulli check infrastructure/website` | Checks a folder. It needs no model |
| `pulli fix infrastructure/website` | Repairs what is open, in your own files. `--show` prints the change and writes nothing |

`--format` gives `text`, `json`, `sarif`, `pdf` or `zip`, and `--output` names the file. `check` ends with 0 when the line is closed, 1 when a check is open, and 2 when Pulli could not check. `gen` ends with 3 when it has a question, which you answer with `--answer`.

`check` follows modules in the same repository and reads `terraform.tfvars` and `*.auto.tfvars`. `fix` refuses such a stack for now and says so.

`fix` changes only the blocks it had to change. Comments, order and spacing elsewhere stay as they are.

## Start it

With the images from `docker compose up --build`, in Pulli's folder:

```
docker compose run --rm -v "C:\work\website:/work" cli check
```

On Linux and macOS, write `-v "$PWD:/work"`, and add `--user "$(id -u)"` on Linux so that the files stay yours.

Without Compose you need Docker and [uv](https://docs.astral.sh/uv/). Build the sandbox once with `docker build -t pulli/sandbox:local infra/sandbox`, then run `uv run --project apps/api pulli check <folder>`.

## In an assistant

`pulli mcp` offers `check`, `fix` and `gen` over the Model Context Protocol. An assistant can then check the Terraform it writes, before you see it. For Claude Code, in the folder of your code:

```
claude mcp add pulli -- uv run --project /path/to/pulli/apps/api pulli mcp
```

For programs with a settings file:

```json
{
  "mcpServers": {
    "pulli": { "command": "uv", "args": ["run", "--project", "/path/to/pulli/apps/api", "pulli", "mcp"] }
  }
}
```

The tools only look into folders below the one the assistant works in, and they never write. `fix` and `gen` hand back the files, and the assistant writes them, or not.
