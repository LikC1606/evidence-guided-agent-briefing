import { useCallback, useMemo, useState } from 'react';
import type { LiteratureActionId, LiteratureIndex, LiteratureTaskState } from './types';
import { LiteratureApiClient, LiteratureApiError } from './literatureApiClient';

export interface UseLiteratureWorkspaceOptions {
  client: LiteratureApiClient;
  questRoot: string;
}

export interface LiteratureWorkspaceState {
  index: LiteratureIndex | null;
  currentTask: LiteratureTaskState | null;
  currentTaskSlug: string | null;
  loading: boolean;
  error: string | null;
}

export function useLiteratureWorkspace(options: UseLiteratureWorkspaceOptions) {
  const { client, questRoot } = options;
  const [state, setState] = useState<LiteratureWorkspaceState>({
    index: null,
    currentTask: null,
    currentTaskSlug: null,
    loading: false,
    error: null,
  });

  const run = useCallback(async <T>(operation: () => Promise<T>): Promise<T | null> => {
    setState((prev) => ({ ...prev, loading: true, error: null }));
    try {
      return await operation();
    } catch (error) {
      const message = error instanceof LiteratureApiError ? error.response.error || error.message : error instanceof Error ? error.message : String(error);
      setState((prev) => ({ ...prev, loading: false, error: message }));
      return null;
    }
  }, []);

  const refreshIndex = useCallback(async () => {
    const response = await run(() => client.list(questRoot, { refresh: true }));
    if (!response?.payload) return;
    setState((prev) => ({ ...prev, index: response.payload.index, loading: false }));
  }, [client, questRoot, run]);

  const openTask = useCallback(async (taskSlug: string) => {
    const response = await run(() => client.get(questRoot, taskSlug, { refreshIndex: true }));
    if (!response?.payload) return;
    setState((prev) => ({
      ...prev,
      currentTask: response.payload.state,
      currentTaskSlug: taskSlug,
      loading: false,
    }));
  }, [client, questRoot, run]);

  const runAction = useCallback(async (taskSlug: string, actionId: LiteratureActionId, overwrite = true) => {
    const response = await run(() => client.action(questRoot, taskSlug, actionId, { overwrite }));
    if (!response?.payload) return null;
    setState((prev) => ({
      ...prev,
      index: response.payload.index || prev.index,
      currentTask: response.payload.state || prev.currentTask,
      currentTaskSlug: response.payload.state?.task_slug || prev.currentTaskSlug,
      loading: false,
    }));
    return response.payload.result;
  }, [client, questRoot, run]);

  const renderPreview = useCallback(async () => {
    const response = await run(() => client.preview(questRoot, { overwrite: true }));
    if (!response?.payload) return null;
    setState((prev) => ({ ...prev, index: response.payload.index, loading: false }));
    return response.payload.preview_path;
  }, [client, questRoot, run]);

  const readyTasks = useMemo(
    () => state.index?.tasks.filter((task) => task.status === 'ready_for_downstream_stage') || [],
    [state.index],
  );

  return {
    ...state,
    readyTasks,
    refreshIndex,
    openTask,
    runAction,
    renderPreview,
  };
}
