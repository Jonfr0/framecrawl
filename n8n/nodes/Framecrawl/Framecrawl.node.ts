import { NodeApiError, NodeConnectionTypes, NodeOperationError } from 'n8n-workflow';
import type { IDataObject, JsonObject, IExecuteFunctions, INodeExecutionData, INodeType, INodeTypeDescription } from 'n8n-workflow';

const api = 'https://api.framecrawl.com/v1';

export class Framecrawl implements INodeType {
	description: INodeTypeDescription = {
		displayName: 'Framecrawl',
		name: 'framecrawl',
		icon: { light: 'file:framecrawl.svg', dark: 'file:framecrawl.dark.svg' },
		group: ['transform'],
		version: 1,
		usableAsTool: true,
		subtitle: '={{$parameter["operation"]}}',
		description: 'Discover videos and extract timestamped captions or transcripts',
		defaults: { name: 'Framecrawl' },
		inputs: [NodeConnectionTypes.Main],
		outputs: [NodeConnectionTypes.Main],
		credentials: [{
			name: 'framecrawlApi',
			required: true,
			displayOptions: { show: { operation: ['start', 'get'] } },
		}],
		properties: [
			{
				displayName: 'Operation',
				name: 'operation',
				type: 'options',
				noDataExpression: true,
				options: [
					{ name: 'Find Videos', value: 'discover', action: 'Find videos on a page', description: 'List embedded videos without transcribing them' },
					{ name: 'Get Captions', value: 'captions', action: 'Get free captions', description: 'Extract existing captions using the free tier' },
					{ name: 'Get Transcription', value: 'get', action: 'Get a transcription job', description: 'Check job status, actual cost and transcript' },
					{ name: 'Start Transcription', value: 'start', action: 'Start a transcription job', description: 'Submit one video or podcast per item with a spending limit' },
				],
				default: 'discover',
			},
			{
				displayName: 'URL',
				name: 'url',
				type: 'string',
				default: '',
				required: true,
				placeholder: 'https://example.com/webinar',
				description: 'Public page or media URL you have permission to process',
				displayOptions: { hide: { operation: ['get'] } },
			},
			{
				displayName: 'Additional Options',
				name: 'options',
				type: 'collection',
				placeholder: 'Add Option',
				default: {},
				options: [
					{
						displayName: 'Referring Page URL',
						name: 'referer',
						type: 'string',
						default: '',
						description: 'Original page containing the selected video, if required by the player',
					},
				],
				displayOptions: { show: { operation: ['start', 'captions'] } },
			},
			{
				displayName: 'Each input item starts a separate job. The limit applies to each job. A new execution can incur new charges.',
				name: 'chargeNotice',
				type: 'notice',
				default: '',
				displayOptions: { show: { operation: ['start'] } },
			},
			{
				displayName: 'Spending Limit per Item (US Cents)',
				name: 'maxCents',
				noDataExpression: true,
				type: 'number',
				typeOptions: { minValue: 0, numberPrecision: 0 },
				required: true,
				default: 0,
				description: 'Set a positive integer to authorize a charge up to this amount for each item. Zero prevents submission.',
				displayOptions: { show: { operation: ['start'] } },
			},
			{
				displayName: 'Job ID',
				name: 'jobId',
				type: 'string',
				required: true,
				default: '={{ $json.id }}',
				description: 'ID returned by Start Transcription',
				displayOptions: { show: { operation: ['get'] } },
			},
		],
	};

	async execute(this: IExecuteFunctions): Promise<INodeExecutionData[][]> {
		const items = this.getInputData();
		const output: INodeExecutionData[] = [];
		for (let i = 0; i < items.length; i++) {
			try {
				const operation = this.getNodeParameter('operation', i) as string;
				const text = (name: string) => String(this.getNodeParameter(name, i) ?? '').trim();
				const fail = (message: string) => new NodeOperationError(this.getNode(), message, { itemIndex: i });
				const mediaUrl = (value: string) => {
					if (!/^https?:\/\/[^\s/?#]+/i.test(value)) throw fail('Enter a public HTTP or HTTPS URL');
					return value;
				};
				let json: IDataObject;
				if (operation === 'get') {
					const id = text('jobId');
					if (!/^batch_[a-zA-Z0-9_-]+$/.test(id)) throw fail('Enter a valid Framecrawl job ID');
					json = await this.helpers.httpRequestWithAuthentication.call(this, 'framecrawlApi', {
						method: 'GET', url: api + '/batch/jobs/' + id, json: true,
					});
				} else if (operation === 'discover') {
					json = await this.helpers.httpRequest({
						method: 'POST', url: api + '/discover', body: { url: mediaUrl(text('url')) }, json: true,
					});
				} else {
					const options = this.getNodeParameter('options', i, {}) as IDataObject;
					const referer = String(options.referer ?? '').trim();
					const item = { url: mediaUrl(text('url')), ...(referer && { referer: mediaUrl(referer) }) };
					if (operation === 'captions') {
						json = await this.helpers.httpRequest({
							method: 'POST', url: api + '/transcribe', json: true,
							body: { ...item, format: 'json', timestamps: true, prefer_captions: true },
						});
					} else if (operation === 'start') {
						const cap = this.getNodeParameter('maxCents', i);
						if (typeof cap !== 'number' || !Number.isSafeInteger(cap) || cap < 1) {
							throw fail('Set a positive whole number of cents per item to authorize transcription');
						}
						const id = ['n8n', this.getNode().id, this.getExecutionId(), this.evaluateExpression('={{ $runIndex }}', i), i].join('-');
						json = await this.helpers.httpRequestWithAuthentication.call(this, 'framecrawlApi', {
							method: 'POST', url: api + '/batch/jobs', json: true,
							body: { items: [item], timestamps: true, prefer_captions: true, spend_limit_cents: cap, idempotency_key: id },
						});
					} else {
						throw fail('Select a supported operation');
					}
				}
				output.push({ json, pairedItem: { item: i } });
			} catch (error) {
				if (!this.continueOnFail()) {
					if (error instanceof Error && error instanceof NodeOperationError) throw new NodeOperationError(this.getNode(), error.message, { itemIndex: i });
					throw new NodeApiError(this.getNode(), error as JsonObject, { itemIndex: i });
				}
				output.push({ json: { error: error instanceof Error ? error.message : 'Framecrawl request failed' }, pairedItem: { item: i } });
			}
		}
		return [output];
	}
}
