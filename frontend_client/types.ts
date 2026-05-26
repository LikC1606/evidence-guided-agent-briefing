export type LiteratureApiStatus = 'ok' | 'error';

export type LiteratureUiStatus =
  | 'not_started'
  | 'search_in_progress'
  | 'human_brief_ready'
  | 'under_human_review'
  | 'agent_context_ready'
  | 'ready_for_downstream_stage';

export type LiteratureProfile =
  | 'unknown'
  | 'minimal-public-search'
  | 'local-library-first'
  | 'public-mcp-rich'
  | 'multi-hop-verification'
  | 'human-document-figures';

export type LiteratureActionId =
  | 'refresh_task_state'
  | 'refresh_literature_index'
  | 'render_frontend_preview'
  | 'run_search_pass'
  | 'export_deepscientist_bundle'
  | 'compile_agent_context'
  | 'route_downstream'
  | 'open_review_brief'
  | 'open_mcp_plan'
  | 'open_multihop_plan'
  | 'open_zotero_plan'
  | 'open_figure_handoff'
  | 'open_agent_context'
  | (string & {});

export interface LiteratureApiResponse<TPayload = unknown> {
  schema_version: number;
  kind: 'literature_frontend_api_response';
  generated_at: string;
  command: 'list' | 'get' | 'action' | 'preview';
  status: LiteratureApiStatus;
  quest_root: string;
  payload?: TPayload;
  error?: string;
}

export interface LiteratureFileRef {
  path: string;
  exists: boolean;
  size_bytes?: number;
  mtime?: string;
  placeholder?: boolean;
}

export interface LiteratureAction {
  id: LiteratureActionId;
  label: string;
  enabled: boolean;
  command_hint?: string;
}

export interface LiteratureFreshness {
  agent_context_stale: boolean;
  reason: string;
  newer_inputs?: string[];
}

export interface LiteraturePaneFiles {
  [name: string]: LiteratureFileRef;
}

export interface LiteratureTaskPanes {
  search: LiteraturePaneFiles;
  review: LiteraturePaneFiles;
  agent: LiteraturePaneFiles;
  figures: LiteraturePaneFiles;
  [pane: string]: LiteraturePaneFiles;
}

export interface LiteratureArtifactCounts {
  source_docs: number;
  parsed_docs: number;
  paper_notes: number;
  figure_candidates: number;
  figure_finals: number;
  [name: string]: number;
}

export interface LiteratureTaskState {
  schema_version: number;
  kind: 'evidence_guided_agent_briefing_frontend_state';
  generated_at: string;
  task_slug: string;
  task_root: string;
  quest_root: string | null;
  quest_id: string | null;
  status: LiteratureUiStatus;
  search_status?: string | null;
  review_status?: string | null;
  agent_context_status?: string | null;
  profile: LiteratureProfile | string;
  recommended_next_skill?: string | null;
  freshness: LiteratureFreshness;
  counts: LiteratureArtifactCounts;
  panes: LiteratureTaskPanes;
  actions: LiteratureAction[];
  source_of_truth: string[];
}

export interface LiteratureTaskCard {
  task_slug: string;
  task_root: string;
  frontend_state: string;
  status: LiteratureUiStatus | string;
  profile: LiteratureProfile | string;
  recommended_next_skill?: string | null;
  agent_context_stale: boolean;
  review_brief?: string | null;
  agent_context?: string | null;
  counts: Partial<LiteratureArtifactCounts>;
  enabled_actions: string[];
  generated_at?: string;
}

export interface LiteratureIndexAggregate {
  task_count: number;
  ready_for_downstream_stage: number;
  agent_context_stale: number;
  by_status: Record<string, number>;
  by_profile: Record<string, number>;
}

export interface LiteratureIndexError {
  task_root: string;
  error: string;
}

export interface LiteratureIndex {
  schema_version: number;
  kind: 'evidence_guided_agent_briefing_frontend_index';
  generated_at: string;
  quest_root: string;
  quest_id: string;
  index_files: {
    primary: string;
    artifact_projection: string;
  };
  aggregate: LiteratureIndexAggregate;
  tasks: LiteratureTaskCard[];
  errors: LiteratureIndexError[];
  frontend_contract: {
    entrypoint: string;
    task_state_file: string;
    source_of_truth: string;
  };
}

export interface LiteratureActionResult {
  schema_version: number;
  kind: 'literature_frontend_action_result';
  generated_at: string;
  action_id: LiteratureActionId;
  status: 'ok' | 'error' | string;
  quest_root: string;
  task_slug: string;
  task_root: string;
  frontend_index: string;
  frontend_state: string;
  detail: Record<string, unknown>;
}

export interface LiteratureListPayload {
  index_path: string;
  index: LiteratureIndex;
}

export interface LiteratureGetPayload {
  task_slug: string;
  state_path: string;
  state: LiteratureTaskState;
}

export interface LiteratureActionPayload {
  task_slug: string;
  action_id: LiteratureActionId;
  result_path: string;
  result: LiteratureActionResult;
  index_path: string;
  index: LiteratureIndex | null;
  state_path?: string;
  state?: LiteratureTaskState;
}

export interface LiteraturePreviewPayload {
  preview_path: string;
  preview_exists: boolean;
  index_path: string;
  index: LiteratureIndex;
}

export type LiteratureListResponse = LiteratureApiResponse<LiteratureListPayload>;
export type LiteratureGetResponse = LiteratureApiResponse<LiteratureGetPayload>;
export type LiteratureActionResponse = LiteratureApiResponse<LiteratureActionPayload>;
export type LiteraturePreviewResponse = LiteratureApiResponse<LiteraturePreviewPayload>;
