import type {
  LiteratureActionId,
  LiteratureActionResponse,
  LiteratureApiResponse,
  LiteratureGetResponse,
  LiteratureListResponse,
  LiteraturePreviewResponse,
} from './types';

export interface LiteratureApiTransportRequest {
  command: 'list' | 'get' | 'action' | 'preview';
  args: string[];
}

export type LiteratureApiTransport = <TResponse extends LiteratureApiResponse>(
  request: LiteratureApiTransportRequest,
) => Promise<TResponse>;

export interface LiteratureApiClientOptions {
  transport: LiteratureApiTransport;
}

export class LiteratureApiError extends Error {
  response: LiteratureApiResponse;

  constructor(response: LiteratureApiResponse) {
    super(response.error || `Literature API ${response.command} failed`);
    this.name = 'LiteratureApiError';
    this.response = response;
  }
}

function assertOk<TResponse extends LiteratureApiResponse>(response: TResponse): TResponse {
  if (response.status !== 'ok') {
    throw new LiteratureApiError(response);
  }
  return response;
}

export class LiteratureApiClient {
  private readonly transport: LiteratureApiTransport;

  constructor(options: LiteratureApiClientOptions) {
    this.transport = options.transport;
  }

  async list(questRoot: string, options: { refresh?: boolean } = {}): Promise<LiteratureListResponse> {
    const args = [questRoot];
    if (options.refresh) args.push('--refresh');
    return assertOk(await this.transport<LiteratureListResponse>({ command: 'list', args }));
  }

  async get(
    questRoot: string,
    taskSlug: string,
    options: { refreshIndex?: boolean } = {},
  ): Promise<LiteratureGetResponse> {
    const args = [questRoot, taskSlug];
    if (options.refreshIndex) args.push('--refresh-index');
    return assertOk(await this.transport<LiteratureGetResponse>({ command: 'get', args }));
  }

  async action(
    questRoot: string,
    taskSlug: string,
    actionId: LiteratureActionId,
    options: { overwrite?: boolean } = {},
  ): Promise<LiteratureActionResponse> {
    const args = [questRoot, taskSlug, actionId];
    if (options.overwrite) args.push('--overwrite');
    return assertOk(await this.transport<LiteratureActionResponse>({ command: 'action', args }));
  }

  async preview(questRoot: string, options: { overwrite?: boolean } = {}): Promise<LiteraturePreviewResponse> {
    const args = [questRoot];
    if (options.overwrite) args.push('--overwrite');
    return assertOk(await this.transport<LiteraturePreviewResponse>({ command: 'preview', args }));
  }
}

export function createFetchTransport(endpoint: string): LiteratureApiTransport {
  return async <TResponse extends LiteratureApiResponse>(request: LiteratureApiTransportRequest) => {
    const response = await fetch(endpoint, {
      method: 'POST',
      headers: { 'content-type': 'application/json' },
      body: JSON.stringify(request),
    });
    if (!response.ok) {
      const text = await response.text();
      throw new Error(`Literature API HTTP ${response.status}: ${text}`);
    }
    return (await response.json()) as TResponse;
  };
}

export function createCliBridgeTransport(runCli: (argv: string[]) => Promise<string>): LiteratureApiTransport {
  return async <TResponse extends LiteratureApiResponse>(request: LiteratureApiTransportRequest) => {
    const stdout = await runCli([request.command, ...request.args]);
    return JSON.parse(stdout) as TResponse;
  };
}
