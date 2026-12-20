# Framecrawl for Zapier

A Zapier integration with two actions:

- **Find Videos on Page** lists the videos embedded on a public web page. It is free and transcribes nothing.
- **Transcribe Media** sends one public video, podcast or audio URL to Framecrawl Cloud with a spending limit. The step waits until the job finishes and returns the timestamped Markdown transcript, segments and the amount spent.

The integration is not in the Zapier App Directory yet.

## How Transcribe Media waits

Zapier ends a step after 30 seconds, so the action starts a [batch job](../docs/cloud.md) with a Zapier callback URL as its webhook. Framecrawl calls it when the job finishes, and Zapier resumes the step and fetches the result. The job's idempotency key comes from that callback URL, so a Zapier retry of the same step reuses the job instead of paying twice. A job that fails or hits its limit stops the Zap and reports what it spent.

Spending Limit is required and must be at least 1 cent. Each Zap run can start a new paid job. Check [pricing](https://framecrawl.com/pricing/) first.

## Develop

```bash
npm install
npm test
npx -p zapier-platform-cli zapier-platform validate
npx -p zapier-platform-cli zapier-platform push
```

Tests use a fake request object and never call the API. To try a version against another deployment, the integration owner can set `FRAMECRAWL_API_BASE` with `zapier-platform env:set`.
