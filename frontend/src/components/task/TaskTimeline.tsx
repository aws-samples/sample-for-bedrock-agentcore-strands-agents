/**
 * TaskTimeline - Timeline view of subtasks
 *
 * Displays subtasks in a vertical timeline with status indicators
 */

import React from 'react';
import type { SubTask } from './TaskPlanView';

interface TaskTimelineProps {
  subtasks: SubTask[];
  onSubtaskClick?: (subtask: SubTask) => void;
}

const getStatusIcon = (status: SubTask['status']): string => {
  switch (status) {
    case 'completed':
      return '✓';
    case 'failed':
      return '✗';
    case 'running':
      return '🔄';
    case 'pending':
      return '⏸';
    default:
      return '⊙';
  }
};

const getStatusClass = (status: SubTask['status']): string => {
  return `status-${status}`;
};

const getScoreColor = (score?: number): string => {
  if (!score) return '#6b7280';
  if (score >= 70) return '#059669';
  if (score >= 50) return '#d97706';
  return '#dc2626';
};

export const TaskTimeline: React.FC<TaskTimelineProps> = ({
  subtasks,
  onSubtaskClick,
}) => {
  return (
    <div className="task-timeline">
      {subtasks.map((subtask, index) => {
        const isLast = index === subtasks.length - 1;
        const hasDependencies = subtask.dependencies.length > 0;

        return (
          <div key={subtask.id} className="timeline-item">
            {/* Connector line */}
            {!isLast && <div className="connector-line" />}

            {/* Timeline node */}
            <div
              className={`timeline-node ${getStatusClass(subtask.status)}`}
              onClick={() => onSubtaskClick?.(subtask)}
            >
              {/* Status indicator */}
              <div className="status-indicator">
                <span className="status-icon">
                  {getStatusIcon(subtask.status)}
                </span>
              </div>

              {/* Subtask content */}
              <div className="subtask-content">
                <div className="subtask-header">
                  <span className="subtask-id">{subtask.id}</span>
                  <span className="tool-badge">{subtask.tool_name}</span>
                </div>

                <p className="subtask-description">{subtask.description}</p>

                {/* Metadata row */}
                <div className="subtask-meta">
                  {subtask.status === 'completed' && subtask.verification_score !== undefined && (
                    <span
                      className="score-badge"
                      style={{ color: getScoreColor(subtask.verification_score) }}
                    >
                      Score: {subtask.verification_score}/100
                    </span>
                  )}

                  {hasDependencies && (
                    <span className="dependencies-badge">
                      Depends on: {subtask.dependencies.join(', ')}
                    </span>
                  )}

                  {subtask.can_parallel && (
                    <span className="parallel-badge">
                      ⚡ Parallel
                    </span>
                  )}

                  {subtask.status === 'running' && (
                    <span className="running-indicator">
                      <span className="pulse-dot" />
                      Running...
                    </span>
                  )}
                </div>

                {/* Error message */}
                {subtask.status === 'failed' && subtask.error_message && (
                  <div className="error-message">
                    <span className="error-icon">⚠️</span>
                    {subtask.error_message}
                  </div>
                )}
              </div>
            </div>
          </div>
        );
      })}

      <style>{`
        .task-timeline {
          position: relative;
          padding: 8px 0;
        }

        .timeline-item {
          position: relative;
          margin-bottom: 12px;
        }

        .connector-line {
          position: absolute;
          left: 20px;
          top: 48px;
          width: 2px;
          height: calc(100% + 12px);
          background: #e5e7eb;
          z-index: 0;
        }

        .timeline-node {
          position: relative;
          display: flex;
          gap: 12px;
          padding: 12px;
          background: white;
          border: 1px solid #e5e7eb;
          border-radius: 8px;
          cursor: pointer;
          transition: all 0.2s;
          z-index: 1;
        }

        .timeline-node:hover {
          border-color: #3b82f6;
          box-shadow: 0 2px 4px rgba(0, 0, 0, 0.1);
        }

        .timeline-node.status-completed {
          background: #f0fdf4;
          border-color: #bbf7d0;
        }

        .timeline-node.status-failed {
          background: #fef2f2;
          border-color: #fecaca;
        }

        .timeline-node.status-running {
          background: #eff6ff;
          border-color: #bfdbfe;
        }

        .status-indicator {
          flex-shrink: 0;
          width: 40px;
          height: 40px;
          display: flex;
          align-items: center;
          justify-content: center;
          border-radius: 50%;
          background: #f3f4f6;
          font-size: 20px;
        }

        .status-completed .status-indicator {
          background: #d1fae5;
        }

        .status-failed .status-indicator {
          background: #fee2e2;
        }

        .status-running .status-indicator {
          background: #dbeafe;
        }

        .status-icon {
          display: block;
        }

        .subtask-content {
          flex: 1;
          min-width: 0;
        }

        .subtask-header {
          display: flex;
          align-items: center;
          gap: 8px;
          margin-bottom: 6px;
        }

        .subtask-id {
          font-size: 12px;
          font-weight: 600;
          color: #6b7280;
          font-family: 'Monaco', 'Courier New', monospace;
        }

        .tool-badge {
          padding: 2px 8px;
          background: #f3f4f6;
          border-radius: 4px;
          font-size: 11px;
          font-weight: 500;
          color: #4b5563;
        }

        .subtask-description {
          margin: 0 0 8px 0;
          font-size: 14px;
          color: #111827;
          line-height: 1.5;
        }

        .subtask-meta {
          display: flex;
          flex-wrap: wrap;
          gap: 8px;
          font-size: 12px;
        }

        .score-badge {
          font-weight: 600;
        }

        .dependencies-badge {
          color: #6b7280;
          font-style: italic;
        }

        .parallel-badge {
          color: #7c3aed;
          font-weight: 500;
        }

        .running-indicator {
          display: flex;
          align-items: center;
          gap: 6px;
          color: #2563eb;
          font-weight: 500;
        }

        .pulse-dot {
          width: 8px;
          height: 8px;
          background: #3b82f6;
          border-radius: 50%;
          animation: pulse 1.5s ease-in-out infinite;
        }

        @keyframes pulse {
          0%, 100% {
            opacity: 1;
            transform: scale(1);
          }
          50% {
            opacity: 0.5;
            transform: scale(1.2);
          }
        }

        .error-message {
          margin-top: 8px;
          padding: 8px;
          background: #fef2f2;
          border: 1px solid #fecaca;
          border-radius: 4px;
          font-size: 13px;
          color: #991b1b;
          display: flex;
          align-items: flex-start;
          gap: 6px;
        }

        .error-icon {
          flex-shrink: 0;
        }
      `}</style>
    </div>
  );
};
