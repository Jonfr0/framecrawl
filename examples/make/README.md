# Framecrawl for Make

[This blueprint](podcast-transcript.blueprint.json) sends one public podcast episode or audio file to [Framecrawl Cloud](https://framecrawl.com) with a spending limit. It checks the job every 30 seconds and downloads the timestamped Markdown transcript when the job finishes.

## Import

1. In Make, create a scenario. Open the **⋮** menu and select **Import blueprint**.
2. Open **Set episode and spending limit** and fill in:
   - `api_key`: a [Framecrawl API key](https://framecrawl.com/dashboard/#keys). Create a separate key for Make so you can track and revoke it.
   - `episode_url`: a public audio or video URL you have permission to process.
   - `spend_limit_cents`: the most this run may spend, in cents. The default is 30.
   - `approve_charge`: set to `true` once you have checked [pricing](https://framecrawl.com/pricing/). Until then the scenario stops before calling the API.
3. Select **Run once**. Open **Download transcript** for the `markdown` field.

The scenario checks up to 20 times, so it waits about 10 minutes. For longer episodes, raise the repeat count in **Check up to 20 times**. A job that hits the spending limit stops and reports what it spent.

## How it works

| Module | Purpose |
| --- | --- |
| Set episode and spending limit | Inputs and approval |
| Start capped transcription | `POST /v1/batch/jobs` with `spend_limit_cents` and an idempotency key per run |
| Check up to 20 times, Wait 30 seconds | Polling loop |
| Check job status | `GET /v1/batch/jobs/{id}?results=false` |
| Download transcript | `GET /v1/batch/jobs/{id}/export?format=markdown` once the job is no longer queued or running |
| Stop checking | Marks the run as exported so later checks are skipped |

Each run uses about 25 Make operations. The API key is stored in the scenario. Anyone with access to the scenario can read it.

[Cloud API](../../docs/cloud.md) · [n8n node](../../n8n/README.md) · [MCP setup](../../docs/mcp.md)
