const crypto = require('crypto');
const { version } = require('./package.json');
const { version: platformVersion } = require('zapier-platform-core');

// Only the integration owner can set environment variables, e.g. to test against staging.
const API = process.env.FRAMECRAWL_API_BASE || 'https://api.framecrawl.com/v1';

const publicUrl = (z, value, label) => {
  const url = String(value || '').trim();
  if (!/^https?:\/\/[^\s/?#]+/i.test(url)) throw new z.errors.Error(`${label} must be a public HTTP or HTTPS URL.`, 'InvalidInput', 400);
  return url;
};

const addApiKey = (request, z, bundle) => {
  if (bundle.authData && bundle.authData.api_key && request.url.startsWith(API)) {
    request.headers.Authorization = `Bearer ${bundle.authData.api_key}`;
  }
  return request;
};

const handleErrors = (response, z) => {
  if (response.status >= 400) {
    let detail = response.content;
    try {
      const body = JSON.parse(response.content);
      detail = typeof body.detail === 'string' ? body.detail : JSON.stringify(body.detail || body);
    } catch (e) { /* keep raw text */ }
    if (response.status === 401) throw new z.errors.RefreshAuthError(`Framecrawl rejected the API key: ${detail}`);
    throw new z.errors.Error(`Framecrawl returned HTTP ${response.status}: ${detail}`, 'ApiError', response.status);
  }
  return response;
};

const summarize = (job) => {
  const item = (job.items || [])[0] || {};
  const result = item.result || {};
  return {
    job_id: job.id,
    status: job.status,
    spent_cents: job.spent_cents,
    spend_limit_cents: job.spend_limit_cents,
    url: item.url,
    title: result.title || item.title || null,
    markdown: result.markdown || '',
    segments: result.segments || [],
    error: item.error || null,
  };
};

const startTranscription = async (z, bundle) => {
  const cap = Number(bundle.inputData.spend_limit_cents);
  if (!Number.isSafeInteger(cap) || cap < 1) {
    throw new z.errors.Error('Set Spending Limit to a whole number of cents, 1 or more, to authorize a charge.', 'InvalidInput', 400);
  }
  const item = { url: publicUrl(z, bundle.inputData.url, 'Media URL') };
  if (bundle.inputData.referer) item.referer = publicUrl(z, bundle.inputData.referer, 'Referring Page URL');

  const callbackUrl = z.generateCallbackUrl();
  const response = await z.request({
    url: `${API}/batch/jobs`,
    method: 'POST',
    body: {
      items: [item],
      timestamps: true,
      prefer_captions: true,
      spend_limit_cents: cap,
      // The callback URL is unique to this action run, so a Zapier retry reuses the same job.
      idempotency_key: 'zapier-' + crypto.createHash('sha256').update(callbackUrl).digest('hex').slice(0, 40),
      webhook_url: callbackUrl,
      webhook_secret: crypto.randomBytes(24).toString('hex'),
    },
  });
  return { job_id: response.data.id, status: response.data.status };
};

const finishTranscription = async (z, bundle) => {
  const jobId = (bundle.cleanedRequest && bundle.cleanedRequest.job_id) || (bundle.outputData && bundle.outputData.job_id);
  if (!/^batch_[a-zA-Z0-9_-]+$/.test(String(jobId || ''))) throw new z.errors.Error('Framecrawl did not return a job ID.', 'ApiError', 502);
  const response = await z.request({ url: `${API}/batch/jobs/${jobId}`, params: { results: 'true' } });
  const out = summarize(response.data);
  if (out.status !== 'completed') {
    throw new z.errors.Error(`Transcription ${out.status}: ${out.error || 'no transcript was produced'}. Spent ${out.spent_cents} cents.`, 'JobFailed', 422);
  }
  return out;
};

const findVideos = async (z, bundle) => {
  const response = await z.request({
    url: `${API}/discover`,
    method: 'POST',
    body: { url: publicUrl(z, bundle.inputData.url, 'Page URL') },
  });
  const data = response.data;
  return { ...data, first_video_url: (data.videos && data.videos[0] && data.videos[0].url) || null };
};

const transcriptSample = {
  job_id: 'batch_5cee0a98f141da29',
  status: 'completed',
  spent_cents: 1,
  spend_limit_cents: 30,
  url: 'https://example.com/podcast/episode.mp3',
  title: 'Episode 12',
  markdown: '# Episode 12\n\n[00:00] Welcome to the show.',
  segments: [{ start: 0, text: 'Welcome to the show.' }],
  error: null,
};

module.exports = {
  version,
  platformVersion,
  flags: { cleanInputData: false },
  authentication: {
    type: 'custom',
    fields: [{
      key: 'api_key',
      label: 'API Key',
      type: 'password',
      required: true,
      helpText: 'Create a key in your [Framecrawl dashboard](https://framecrawl.com/dashboard/#keys). Use a separate key for Zapier so you can track and revoke it.',
    }],
    test: { url: `${API}/batch/jobs`, params: { limit: 1 } },
    // Same masked prefix the Framecrawl dashboard shows, so users can tell keys apart.
    connectionLabel: (z, bundle) => `Framecrawl ${String(bundle.authData.api_key || '').slice(0, 14)}…`,
  },
  beforeRequest: [addApiKey],
  afterResponse: [handleErrors],
  creates: {
    transcribe: {
      key: 'transcribe',
      noun: 'Transcript',
      display: {
        label: 'Transcribe Media',
        description: 'Transcribes a public video, podcast or audio URL with a spending limit and waits for the timestamped transcript.',
      },
      operation: {
        inputFields: [
          { key: 'url', label: 'Media URL', required: true, helpText: 'Public video, podcast or audio URL you have permission to process. Use **Find Videos on Page** first for a web page.' },
          { key: 'spend_limit_cents', label: 'Spending Limit (US Cents)', type: 'integer', required: true, helpText: 'Most this step may spend, in cents. Check [pricing](https://framecrawl.com/pricing/) first. Each Zap run can start a new paid job.' },
          { key: 'referer', label: 'Referring Page URL', required: false, helpText: 'Page that contains the video, if the player needs it. Find Videos on Page returns it as `referer`.' },
        ],
        perform: startTranscription,
        performResume: finishTranscription,
        sample: transcriptSample,
        outputFields: [
          { key: 'job_id', label: 'Job ID' },
          { key: 'status', label: 'Status' },
          { key: 'title', label: 'Title' },
          { key: 'markdown', label: 'Transcript (Markdown)' },
          { key: 'spent_cents', label: 'Spent (Cents)', type: 'integer' },
        ],
      },
    },
    find_videos: {
      key: 'find_videos',
      noun: 'Video',
      display: {
        label: 'Find Videos on Page',
        description: 'Lists videos embedded on a public web page. Free, nothing is transcribed.',
      },
      operation: {
        inputFields: [
          { key: 'url', label: 'Page URL', required: true, helpText: 'Public web page you have permission to process.' },
        ],
        perform: findVideos,
        sample: {
          page_url: 'https://www.w3schools.com/html/html5_video.asp',
          page_title: 'HTML Video',
          count: 1,
          status: 'ok',
          first_video_url: 'https://www.w3schools.com/html/mov_bbb.mp4',
          videos: [{ id: 'a1b2c3', url: 'https://www.w3schools.com/html/mov_bbb.mp4', title: 'HTML Video', provider: 'mp4', format: 'mp4', downloadable: true, referer: 'https://www.w3schools.com/html/html5_video.asp' }],
        },
        outputFields: [
          { key: 'count', label: 'Videos Found', type: 'integer' },
          { key: 'first_video_url', label: 'First Video URL' },
        ],
      },
    },
  },
};
