import type { LiteratureActionId, LiteratureFileRef, LiteratureTaskState } from './types';
import { resolveTaskFile, statusTone } from './pathUtils';

export interface LiteratureTaskWorkspaceProps {
  task: LiteratureTaskState;
  onRunAction: (taskSlug: string, actionId: LiteratureActionId) => void;
  onOpenFile?: (absolutePath: string, file: LiteratureFileRef) => void;
}

function FileRow({ task, label, file, onOpenFile }: {
  task: LiteratureTaskState;
  label: string;
  file: LiteratureFileRef;
  onOpenFile?: (absolutePath: string, file: LiteratureFileRef) => void;
}) {
  const absolutePath = resolveTaskFile(task, file);
  return (
    <li data-exists={file.exists} data-placeholder={file.placeholder || false}>
      <button type="button" disabled={!file.exists} onClick={() => onOpenFile?.(absolutePath, file)}>
        {label}
      </button>
      <code>{file.path}</code>
      {!file.exists ? <span>missing</span> : null}
      {file.placeholder ? <span>placeholder</span> : null}
    </li>
  );
}

function Pane({ title, task, files, onOpenFile }: {
  title: string;
  task: LiteratureTaskState;
  files: Record<string, LiteratureFileRef>;
  onOpenFile?: (absolutePath: string, file: LiteratureFileRef) => void;
}) {
  return (
    <section className="literature-pane">
      <h3>{title}</h3>
      <ul>
        {Object.entries(files).map(([label, file]) => (
          <FileRow key={label} task={task} label={label} file={file} onOpenFile={onOpenFile} />
        ))}
      </ul>
    </section>
  );
}

export function LiteratureTaskWorkspace(props: LiteratureTaskWorkspaceProps) {
  const { task, onRunAction, onOpenFile } = props;
  return (
    <section className="literature-task-workspace">
      <header>
        <h2>{task.task_slug}</h2>
        <span data-tone={statusTone(task.status)}>{task.status}</span>
        <span>{task.profile}</span>
        <span>{task.recommended_next_skill || 'no next skill'}</span>
      </header>

      {task.freshness.agent_context_stale ? (
        <aside className="literature-warning">Agent context stale: {task.freshness.reason}</aside>
      ) : null}

      <nav className="literature-actions">
        {task.actions.map((action) => (
          <button
            key={action.id}
            type="button"
            disabled={!action.enabled}
            title={action.command_hint}
            onClick={() => onRunAction(task.task_slug, action.id)}
          >
            {action.label}
          </button>
        ))}
      </nav>

      <div className="literature-panes">
        <Pane title="Search" task={task} files={task.panes.search} onOpenFile={onOpenFile} />
        <Pane title="Review" task={task} files={task.panes.review} onOpenFile={onOpenFile} />
        <Pane title="Agent" task={task} files={task.panes.agent} onOpenFile={onOpenFile} />
        <Pane title="Figures" task={task} files={task.panes.figures} onOpenFile={onOpenFile} />
      </div>
    </section>
  );
}
