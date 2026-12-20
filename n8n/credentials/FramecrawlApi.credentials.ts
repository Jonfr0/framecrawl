import type { IAuthenticateGeneric, ICredentialTestRequest, ICredentialType, INodeProperties } from 'n8n-workflow';

export class FramecrawlApi implements ICredentialType {
	name = 'framecrawlApi';
	icon = { light: 'file:framecrawl.svg', dark: 'file:framecrawl.dark.svg' } as const;
	displayName = 'Framecrawl API';
	documentationUrl = 'https://framecrawl.com/docs/';
	properties: INodeProperties[] = [
		{
			displayName: 'API Key',
			name: 'apiKey',
			type: 'string',
			typeOptions: { password: true },
			default: '',
			required: true,
		},
	];

	authenticate: IAuthenticateGeneric = {
		type: 'generic',
		properties: { headers: { Authorization: '=Bearer {{$credentials.apiKey}}' } },
	};

	test: ICredentialTestRequest = {
		request: {
			baseURL: 'https://api.framecrawl.com',
			url: '/mcp',
			method: 'POST',
			body: { jsonrpc: '2.0', id: 1, method: 'ping' },
		},
	};
}
