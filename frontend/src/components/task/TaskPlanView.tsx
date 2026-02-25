/**
 * TaskPlanView - Main task plan visualization component
 *
 * Displays task plans with timeline and dependency graph views
 */

import React, { useState } from 'react';
import { TaskTimeline } from './TaskTimeline';
import { TaskDependencyGraph } from './TaskDependencyGraph';

export interface SubTask {
  id: string;
  description: string;
  tool_name: string;
  dependencies: string[];
  can_parallel: boolean;
  status: 'pending' | 'running' | 'completed' | 'failed';
  verification_score?: number;
  started_at?: string;
  completed_at?: string;
  error_message?: string;
}

export interface TaskPlan {
  id: string;
  user_goal: string;
  complexity: 'simple' | 'moderate' | 'complex' | 'multi_phase';
  subtasks: SubTask[];
  levels: number;
  total_estimated_duration: number;
  status: 'pending' | 'executing' | 'completed' | 'failed';
}

interface TaskPlanViewProps {
  taskPlan: TaskPlan | null;
  onSubtaskClick?: (subtask: SubTask) => void;
}

type ViewMode = 'timeline' | 'graph';

export const TaskPlanView: React.FC<TaskPlanViewProps> = ({
  taskPlan,
  onSubtaskClick,
}) => {
  const [viewMode, setViewMode] = useState<ViewMode>('timeline');

  if (!taskPlan) {
    return (
      <div className="task-plan-view empty">
        <div className="empty-state">
          <p className="text-muted">No task plan available</p>
        </div>
      </div>
    );
  }

  const completedTasks = taskPlan.subtasks.filter(st => st.status === 'completed').length;
  const failedTasks = taskPlan.subtasks.filter(st => st.status === 'failed').length;
  const progressPercentage = (completedTasks / taskPlan.subtasks.length) * 100;

  return (
    <div className="task-plan-view">
      {/* Header */}
      <div className="plan-header">
        <div className="plan-info">
          <h3 className="plan-title">Task Plan</h3>
          <span className={`complexity-badge complexity-${taskPlan.complexity}`}>
            {taskPlan.complexity}
          </span>
          <span className="subtask-count">
            {taskPlan.subtasks.length} subtasks in {taskPlan.levels} levels
          </span>
        </div>

        {/* View mode toggle */}
        <div className="view-toggle">
          <button
            className={`toggle-btn ${viewMode === 'timeline' ? 'active' : ''}`}
            onClick={() => setViewMode('timeline')}
            title="Timeline View"
          >
            <span className="icon">📊</span>
            Timeline
          </button>
          <button
            className={`toggle-btn ${viewMode === 'graph' ? 'active' : ''}`}
            onClick={() => setViewMode('graph')}
            title="Dependency Graph"
          >
            <span className="icon">🔗</span>
            Graph
          </button>
        </div>
      </div>

      {/* Progress bar */}
      <div className="progress-section">
        <div className="progress-bar">
          <div
            className="progress-fill"
            style={{ width: `${progressPercentage}%` }}
          />
        </div>
        <div className="progress-stats">
          <span className="stat completed">
            ✓ {completedTasks} completed
          </span>
          {failedTasks > 0 && (
            <span className="stat failed">
              ✗ {failedTasks} failed
            </span>
          )}
          <span className="stat remaining">
            ⏸ {taskPlan.subtasks.length - completedTasks - failedTasks} remaining
          </span>
        </div>
      </div>

      {/* Goal */}
      <div className="plan-goal">
        <span className="goal-label">Goal:</span>
        <p className="goal-text">{taskPlan.user_goal}</p>
      </div>

      {/* View content */}
      <div className="plan-content">
        {viewMode === 'timeline' ? (
          <TaskTimeline
            subtasks={taskPlan.subtasks}
            onSubtaskClick={onSubtaskClick}
          />
        ) : (
          <TaskDependencyGraph
            subtasks={taskPlan.subtasks}
            onSubtaskClick={onSubtaskClick}
          />
        )}
      </div>

      <style>{`
        .task-plan-view {
          background: white;
          border-radius: 8px;
          padding: 16px;
          box-shadow: 0 1px 3px rgba(0, 0, 0, 0.1);
        }

        .task-plan-view.empty {
          padding: 32px;
          text-align: center;
        }

        .empty-state {
          color: #6b7280;
        }

        .plan-header {
          display: flex;
          justify-content: space-between;
          align-items: center;
          margin-bottom: 16px;
          padding-bottom: 12px;
          border-bottom: 1px solid #e5e7eb;
        }

        .plan-info {
          display: flex;
          align-items: center;
          gap: 12px;
        }

        .plan-title {
          font-size: 18px;
          font-weight: 600;
          margin: 0;
          color: #111827;
        }

        .complexity-badge {
          padding: 4px 8px;
          border-radius: 4px;
          font-size: 12px;
          font-weight: 500;
          text-transform: uppercase;
        }

        .complexity-simple {
          background: #d1fae5;
          color: #065f46;
        }

        .complexity-moderate {
          background: #fef3c7;
          color: #92400e;
        }

        .complexity-complex {
          background: #fecaca;
          color: #991b1b;
        }

        .complexity-multi_phase {
          background: #ddd6fe;
          color: #5b21b6;
        }

        .subtask-count {
          font-size: 14px;
          color: #6b7280;
        }

        .view-toggle {
          display: flex;
          gap: 8px;
        }

        .toggle-btn {
          display: flex;
          align-items: center;
          gap: 4px;
          padding: 6px 12px;
          border: 1px solid #d1d5db;
          background: white;
          border-radius: 6px;
          font-size: 14px;
          cursor: pointer;
          transition: all 0.2s;
        }

        .toggle-btn:hover {
          background: #f9fafb;
        }

        .toggle-btn.active {
          background: #3b82f6;
          color: white;
          border-color: #3b82f6;
        }

        .toggle-btn .icon {
          font-size: 16px;
        }

        .progress-section {
          margin-bottom: 16px;
        }

        .progress-bar {
          height: 8px;
          background: #e5e7eb;
          border-radius: 4px;
          overflow: hidden;
          margin-bottom: 8px;
        }

        .progress-fill {
          height: 100%;
          background: linear-gradient(90deg, #3b82f6, #2563eb);
          transition: width 0.3s ease;
        }

        .progress-stats {
          display: flex;
          gap: 16px;
          font-size: 13px;
        }

        .stat {
          display: flex;
          align-items: center;
          gap: 4px;
        }

        .stat.completed {
          color: #059669;
        }

        .stat.failed {
          color: #dc2626;
        }

        .stat.remaining {
          color: #6b7280;
        }

        .plan-goal {
          background: #f9fafb;
          padding: 12px;
          border-radius: 6px;
          margin-bottom: 16px;
        }

        .goal-label {
          font-size: 12px;
          font-weight: 600;
          color: #6b7280;
          text-transform: uppercase;
          letter-spacing: 0.05em;
        }

        .goal-text {
          margin: 4px 0 0 0;
          font-size: 14px;
          color: #111827;
          line-height: 1.5;
        }

        .plan-content {
          margin-top: 16px;
        }
      `}</style>
    </div>
  );
};
