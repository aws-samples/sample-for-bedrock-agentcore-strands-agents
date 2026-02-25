/**
 * ReasoningPanel - Displays agent's reasoning process in real-time
 *
 * Shows thinking steps, analysis, planning, execution, and verification stages
 */

import React, { useState, useEffect, useRef } from 'react';

export interface ReasoningStep {
  type: 'analysis' | 'planning' | 'execution' | 'verification' | 'thinking';
  content: string;
  timestamp: string;
  metadata?: Record<string, any>;
}

interface ReasoningPanelProps {
  steps: ReasoningStep[];
  isVisible?: boolean;
  onToggle?: () => void;
}

const getStepIcon = (type: ReasoningStep['type']): string => {
  switch (type) {
    case 'analysis':
      return '🔍';
    case 'planning':
      return '📋';
    case 'execution':
      return '⚙️';
    case 'verification':
      return '✅';
    case 'thinking':
      return '💭';
    default:
      return '💡';
  }
};

const getStepColor = (type: ReasoningStep['type']): string => {
  switch (type) {
    case 'analysis':
      return '#3b82f6';
    case 'planning':
      return '#8b5cf6';
    case 'execution':
      return '#10b981';
    case 'verification':
      return '#f59e0b';
    case 'thinking':
      return '#6b7280';
    default:
      return '#9ca3af';
  }
};

const formatTime = (timestamp: string): string => {
  try {
    const date = new Date(timestamp);
    return date.toLocaleTimeString('en-US', {
      hour: '2-digit',
      minute: '2-digit',
      second: '2-digit',
      hour12: false,
    });
  } catch {
    return timestamp;
  }
};

export const ReasoningPanel: React.FC<ReasoningPanelProps> = ({
  steps,
  isVisible = true,
  onToggle,
}) => {
  const [isCollapsed, setIsCollapsed] = useState(false);
  const [filter, setFilter] = useState<ReasoningStep['type'] | 'all'>('all');
  const scrollRef = useRef<HTMLDivElement>(null);

  // Auto-scroll to bottom when new steps are added
  useEffect(() => {
    if (scrollRef.current && !isCollapsed) {
      scrollRef.current.scrollTop = scrollRef.current.scrollHeight;
    }
  }, [steps, isCollapsed]);

  if (!isVisible) {
    return null;
  }

  const filteredSteps = filter === 'all'
    ? steps
    : steps.filter(step => step.type === filter);

  const stepTypes: Array<ReasoningStep['type'] | 'all'> = [
    'all',
    'thinking',
    'analysis',
    'planning',
    'execution',
    'verification',
  ];

  return (
    <div className={`reasoning-panel ${isCollapsed ? 'collapsed' : ''}`}>
      {/* Header */}
      <div className="panel-header">
        <div className="header-left">
          <span className="panel-icon">🧠</span>
          <h3 className="panel-title">Agent Reasoning</h3>
          <span className="step-count">{steps.length} steps</span>
        </div>

        <div className="header-right">
          <button
            className="collapse-btn"
            onClick={() => setIsCollapsed(!isCollapsed)}
            title={isCollapsed ? 'Expand' : 'Collapse'}
          >
            {isCollapsed ? '▲' : '▼'}
          </button>
          {onToggle && (
            <button
              className="close-btn"
              onClick={onToggle}
              title="Close panel"
            >
              ✕
            </button>
          )}
        </div>
      </div>

      {!isCollapsed && (
        <>
          {/* Filter tabs */}
          <div className="filter-tabs">
            {stepTypes.map(type => (
              <button
                key={type}
                className={`filter-tab ${filter === type ? 'active' : ''}`}
                onClick={() => setFilter(type)}
              >
                {type === 'all' ? '🔘' : getStepIcon(type as ReasoningStep['type'])}
                <span className="tab-label">
                  {type === 'all' ? 'All' : type}
                </span>
              </button>
            ))}
          </div>

          {/* Steps list */}
          <div ref={scrollRef} className="steps-container">
            {filteredSteps.length === 0 ? (
              <div className="empty-state">
                <p>No reasoning steps yet</p>
                <p className="empty-hint">
                  Agent thinking will appear here in real-time
                </p>
              </div>
            ) : (
              <div className="steps-list">
                {filteredSteps.map((step, index) => (
                  <div key={index} className="step-item">
                    <div
                      className="step-indicator"
                      style={{ background: getStepColor(step.type) }}
                    >
                      <span className="step-icon">{getStepIcon(step.type)}</span>
                    </div>

                    <div className="step-content">
                      <div className="step-header">
                        <span className="step-type">{step.type}</span>
                        <span className="step-time">{formatTime(step.timestamp)}</span>
                      </div>
                      <p className="step-text">{step.content}</p>

                      {step.metadata && Object.keys(step.metadata).length > 0 && (
                        <div className="step-metadata">
                          {Object.entries(step.metadata).map(([key, value]) => (
                            <div key={key} className="meta-item">
                              <span className="meta-key">{key}:</span>
                              <span className="meta-value">
                                {JSON.stringify(value)}
                              </span>
                            </div>
                          ))}
                        </div>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </>
      )}

      <style>{`
        .reasoning-panel {
          width: 100%;
          background: white;
          border: 1px solid #e5e7eb;
          border-radius: 8px;
          overflow: hidden;
          display: flex;
          flex-direction: column;
          box-shadow: 0 1px 3px rgba(0, 0, 0, 0.1);
        }

        .reasoning-panel.collapsed {
          height: auto;
        }

        .panel-header {
          display: flex;
          justify-content: space-between;
          align-items: center;
          padding: 12px 16px;
          background: #f9fafb;
          border-bottom: 1px solid #e5e7eb;
        }

        .header-left {
          display: flex;
          align-items: center;
          gap: 8px;
        }

        .panel-icon {
          font-size: 20px;
        }

        .panel-title {
          margin: 0;
          font-size: 16px;
          font-weight: 600;
          color: #111827;
        }

        .step-count {
          padding: 2px 8px;
          background: #e5e7eb;
          border-radius: 12px;
          font-size: 12px;
          font-weight: 500;
          color: #6b7280;
        }

        .header-right {
          display: flex;
          gap: 4px;
        }

        .collapse-btn,
        .close-btn {
          width: 28px;
          height: 28px;
          display: flex;
          align-items: center;
          justify-content: center;
          border: none;
          background: transparent;
          color: #6b7280;
          cursor: pointer;
          border-radius: 4px;
          font-size: 14px;
          transition: all 0.2s;
        }

        .collapse-btn:hover,
        .close-btn:hover {
          background: #e5e7eb;
          color: #111827;
        }

        .filter-tabs {
          display: flex;
          gap: 4px;
          padding: 8px 12px;
          background: #f9fafb;
          border-bottom: 1px solid #e5e7eb;
          overflow-x: auto;
        }

        .filter-tab {
          display: flex;
          align-items: center;
          gap: 4px;
          padding: 4px 12px;
          border: 1px solid #d1d5db;
          background: white;
          border-radius: 6px;
          font-size: 12px;
          font-weight: 500;
          color: #6b7280;
          cursor: pointer;
          white-space: nowrap;
          transition: all 0.2s;
        }

        .filter-tab:hover {
          background: #f3f4f6;
        }

        .filter-tab.active {
          background: #3b82f6;
          color: white;
          border-color: #3b82f6;
        }

        .tab-label {
          text-transform: capitalize;
        }

        .steps-container {
          flex: 1;
          overflow-y: auto;
          max-height: 400px;
        }

        .empty-state {
          padding: 48px 24px;
          text-align: center;
          color: #6b7280;
        }

        .empty-state p {
          margin: 0 0 8px 0;
        }

        .empty-hint {
          font-size: 13px;
          opacity: 0.7;
        }

        .steps-list {
          padding: 12px;
        }

        .step-item {
          display: flex;
          gap: 12px;
          margin-bottom: 16px;
          animation: fadeIn 0.3s ease-in;
        }

        @keyframes fadeIn {
          from {
            opacity: 0;
            transform: translateY(-8px);
          }
          to {
            opacity: 1;
            transform: translateY(0);
          }
        }

        .step-indicator {
          flex-shrink: 0;
          width: 32px;
          height: 32px;
          display: flex;
          align-items: center;
          justify-content: center;
          border-radius: 50%;
          font-size: 16px;
        }

        .step-content {
          flex: 1;
          min-width: 0;
        }

        .step-header {
          display: flex;
          justify-content: space-between;
          align-items: center;
          margin-bottom: 4px;
        }

        .step-type {
          font-size: 12px;
          font-weight: 600;
          color: #111827;
          text-transform: capitalize;
        }

        .step-time {
          font-size: 11px;
          color: #9ca3af;
          font-family: 'Monaco', 'Courier New', monospace;
        }

        .step-text {
          margin: 0;
          font-size: 13px;
          line-height: 1.5;
          color: #374151;
        }

        .step-metadata {
          margin-top: 8px;
          padding: 8px;
          background: #f9fafb;
          border-radius: 4px;
          font-size: 12px;
        }

        .meta-item {
          display: flex;
          gap: 6px;
          margin-bottom: 4px;
        }

        .meta-item:last-child {
          margin-bottom: 0;
        }

        .meta-key {
          font-weight: 600;
          color: #6b7280;
        }

        .meta-value {
          color: #374151;
          font-family: 'Monaco', 'Courier New', monospace;
        }
      `}</style>
    </div>
  );
};
