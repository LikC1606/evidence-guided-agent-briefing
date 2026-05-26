# Evidence-Guided Agent Briefing Frontend Client

This folder is a portable TypeScript integration kit for a DeepScientist frontend.
It is intentionally framework-light: the API client has no React dependency, while the hook and example components can be copied into a React app.

## Files

- `index.ts`: barrel exports for quick integration.
- `types.ts`: TypeScript types for API envelopes, quest index, task state, actions, and preview payloads.
- `literatureApiClient.ts`: small client around `literature_frontend_api.py` commands.
- `pathUtils.ts`: path and status helpers.
- `useLiteratureWorkspace.ts`: React hook for loading index/task state and running actions.
- `LiteratureDashboard.example.tsx`: quest-level card dashboard example.
- `LiteratureTaskWorkspace.example.tsx`: task-level pane/action workspace example.

## Backend bridge options

The client expects a transport that accepts:

```ts
{
  command: 'list' | 'get' | 'action' | 'preview',
  args: string[]
}
```

and returns the JSON emitted by:

```bash
scripts/literature_frontend_api.py <command> ...
```

### HTTP bridge

If your backend exposes an HTTP endpoint that calls `literature_frontend_api.py`, use:

```ts
import { LiteratureApiClient, createFetchTransport } from './literatureApiClient';

const client = new LiteratureApiClient({
  transport: createFetchTransport('/api/evidence-guided-agent-briefing'),
});
```

### CLI bridge

If your app shell can run local commands, use:

```ts
import { LiteratureApiClient, createCliBridgeTransport } from './literatureApiClient';

const client = new LiteratureApiClient({
  transport: createCliBridgeTransport(async (argv) => {
    return runLocalCommand([
      'python3',
      '/path/to/evidence-guided-agent-briefing/scripts/literature_frontend_api.py',
      ...argv,
    ]);
  }),
});
```

## React usage sketch

```tsx
const workspace = useLiteratureWorkspace({ client, questRoot });

useEffect(() => {
  workspace.refreshIndex();
}, [workspace.refreshIndex]);

return (
  <>
    {workspace.index ? (
      <LiteratureDashboard
        index={workspace.index}
        selectedTaskSlug={workspace.currentTaskSlug}
        onOpenTask={workspace.openTask}
        onRefresh={workspace.refreshIndex}
        onPreview={workspace.renderPreview}
      />
    ) : null}
    {workspace.currentTask ? (
      <LiteratureTaskWorkspace
        task={workspace.currentTask}
        onRunAction={workspace.runAction}
        onOpenFile={(path) => openEditor(path)}
      />
    ) : null}
  </>
);
```


## HTTP bridge reference implementation

A FastAPI bridge is available at `frontend_bridge/literature_http_bridge.py`.

Set up and start it with:

```bash
frontend_bridge/setup_bridge_venv.sh
export LITERATURE_BRIDGE_ALLOWED_ROOTS=/path/to/quests
frontend_bridge/start_literature_bridge.sh
```

Verify HTTP bridge first:

```bash
frontend_bridge/smoke_http_bridge.sh
```

Then use:

```ts
const client = new LiteratureApiClient({
  transport: createFetchTransport('http://127.0.0.1:8765/api/evidence-guided-agent-briefing'),
});
```

## Safety expectations

- Prefer `literature_frontend_api.py action ...` over directly executing `command_hint`.
- Treat API responses with `status: error` as non-destructive UI callouts.
- Do not let browser-only code run arbitrary local commands; route command execution through a trusted backend or desktop shell bridge.
- Route actions create pending route requests only; they do not mutate `.ds/runtime_state.json`.
