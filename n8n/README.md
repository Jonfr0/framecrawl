# n8n-nodes-framecrawl

Find videos on a public page, retrieve captions and transcribe a selected video or podcast with [Framecrawl](https://framecrawl.com/).

## Install and try it

In a self-hosted n8n instance, open **Settings → Community nodes → Install** and enter `n8n-nodes-framecrawl`. See [n8n's installation guide](https://docs.n8n.io/integrations/community-nodes/installation/).

Import [Find embedded videos](https://github.com/Jonfr0/framecrawl/blob/main/n8n/examples/discover.json) and execute the workflow. The sample reads a public HTML video tutorial. Inspect `videos` for the available players, URLs and referring pages. No credential is needed.

## Operations

- **Find Videos** scans one page and returns candidates without transcribing them.
- **Get Captions** retrieves existing captions on the free tier. It sends no API key and cannot charge your wallet. Free usage limits apply.
- **Start Transcription** submits one media URL per input item and returns a job ID. Set a positive limit in US cents for each item. With ten inputs and a 3¢ limit, the total could reach 30¢. The default of zero prevents submission.
- **Get Transcription** reads the job by ID using the same account. Check `status`, `spent_cents` and `items[0].status` before using `items[0].result.segments` or `items[0].result.markdown`.

## Transcribe one video

1. Create a [Framecrawl API key](https://framecrawl.com/dashboard/#keys) and save it in the **Framecrawl API** credential. Paste only the key. Use media you have permission to process.
2. Select one candidate from **Find Videos**. For the first result, set URL to `{{ $json.videos[0].url }}` and **Additional Options → Referring Page URL** to `{{ $json.videos[0].referer }}`. Skip pages with no results.
3. Choose **Start Transcription**. Check [pricing](https://framecrawl.com/pricing/) before setting the spending limit. Every new workflow execution can create another charge.
4. Connect a **Wait** node, then **Get Transcription**. Keep the default Job ID expression `{{ $json.id }}`. If status is queued or running, loop back to **Wait** with a retry limit. Retry lookup with the same ID, never the submission step.

n8n may retain workflow inputs and outputs. Avoid private links, signed URLs and sensitive recordings.

## Development

Tested with n8n 3.6.8. The only peer is the workflow library provided by n8n. Use Node.js 22, TypeScript and n8n-workflow types to run `npm run build` and `npm test`. The [release workflow](https://github.com/Jonfr0/framecrawl/blob/main/.github/workflows/publish-n8n.yml) includes the exact build and prepublication scan commands.

[API documentation](https://framecrawl.com/docs/) · [Report an issue](https://github.com/Jonfr0/framecrawl/issues) · MIT
