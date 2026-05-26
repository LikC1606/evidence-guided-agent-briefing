import type { LiteratureIndex, LiteratureTaskCard } from './types';
import { statusTone } from './pathUtils';

export interface LiteratureDashboardProps {
  index: LiteratureIndex;
  selectedTaskSlug?: string | null;
  onOpenTask: (taskSlug: string) => void;
  onRefresh: () => void;
  onPreview?: () => void;
}

function StatusBadge({ value }: { value: string }) {
  return <span data-tone={statusTone(value)}>{value}</span>;
}

function LiteratureTaskCardView({ task, selected, onOpenTask }: {
  task: LiteratureTaskCard;
  selected: boolean;
  onOpenTask: (taskSlug: string) => void;
}) {
  return (
    <button type="button" className="literature-task-card" data-selected={selected} onClick={() => onOpenTask(task.task_slug)}>
      <header>
        <strong>{task.task_slug}</strong>
        <StatusBadge value={task.status} />
      </header>
      <dl>
        <dt>Profile</dt>
        <dd>{task.profile}</dd>
        <dt>Next skill</dt>
        <dd>{task.recommended_next_skill || 'not decided'}</dd>
        <dt>Agent context</dt>
        <dd>{task.agent_context_stale ? 'stale' : 'fresh'}</dd>
      </dl>
      <small>{task.enabled_actions.length} enabled actions</small>
    </button>
  );
}

export function LiteratureDashboard(props: LiteratureDashboardProps) {
  const { index, selectedTaskSlug, onOpenTask, onRefresh, onPreview } = props;
  return (
    <section className="literature-dashboard">
      <header>
        <h2>Literature</h2>
        <button type="button" onClick={onRefresh}>Refresh</button>
        {onPreview ? <button type="button" onClick={onPreview}>Preview</button> : null}
      </header>

      <div className="literature-summary">
        <div><strong>{index.aggregate.task_count}</strong><span>tasks</span></div>
        <div><strong>{index.aggregate.ready_for_downstream_stage}</strong><span>ready</span></div>
        <div><strong>{index.aggregate.agent_context_stale}</strong><span>stale</span></div>
      </div>

      {index.errors.length ? (
        <aside className="literature-errors">
          {index.errors.map((error) => <p key={error.task_root}>{error.task_root}: {error.error}</p>)}
        </aside>
      ) : null}

      <div className="literature-task-grid">
        {index.tasks.map((task) => (
          <LiteratureTaskCardView
            key={task.task_slug}
            task={task}
            selected={selectedTaskSlug === task.task_slug}
            onOpenTask={onOpenTask}
          />
        ))}
      </div>
    </section>
  );
}
