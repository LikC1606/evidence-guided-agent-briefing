import type { LiteratureFileRef, LiteratureTaskCard, LiteratureTaskState } from './types';

export function joinPath(...parts: Array<string | null | undefined>): string {
  return parts
    .filter((part): part is string => Boolean(part))
    .join('/')
    .replace(/\/+/g, '/');
}

export function resolveTaskRoot(questRoot: string, task: Pick<LiteratureTaskCard, 'task_root'>): string {
  if (task.task_root.startsWith('/')) return task.task_root;
  return joinPath(questRoot, task.task_root);
}

export function resolveTaskFile(taskState: LiteratureTaskState, file: LiteratureFileRef): string {
  if (file.path.startsWith('/')) return file.path;
  return joinPath(taskState.task_root, file.path);
}

export function actionEnabled(taskState: LiteratureTaskState, actionId: string): boolean {
  return Boolean(taskState.actions.find((action) => action.id === actionId && action.enabled));
}

export function getActionHint(taskState: LiteratureTaskState, actionId: string): string | undefined {
  return taskState.actions.find((action) => action.id === actionId)?.command_hint;
}

export function statusTone(status: string): 'neutral' | 'info' | 'warning' | 'success' | 'danger' {
  if (status === 'ready_for_downstream_stage' || status === 'agent_context_ready') return 'success';
  if (status === 'human_brief_ready') return 'warning';
  if (status === 'under_human_review' || status === 'search_in_progress') return 'info';
  if (status.includes('error') || status.includes('blocked')) return 'danger';
  return 'neutral';
}
