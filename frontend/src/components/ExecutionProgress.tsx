import { useState, useEffect, useRef, useMemo } from 'react';
import type { StreamEvent } from '../types';

interface ExecutionStep {
  id: string;
  name: string;
  status: 'pending' | 'running' | 'completed' | 'error';
  toolName?: string;
  content?: string;
  timestamp: Date;
  duration?: number; // Duration in ms
}

interface ExecutionProgressProps {
  events: StreamEvent[];
  isRunning: boolean;
  showWhenComplete?: boolean; // New prop to control visibility after completion
  savedDurationMs?: number; // Duration from saved execution_data for historical messages
}

// Brain icon for completed state
const BrainIcon = () => (
  <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5} d="M9.663 17h4.673M12 3v1m6.364 1.636l-.707.707M21 12h-1M4 12H3m3.343-5.657l-.707-.707m2.828 9.9a5 5 0 117.072 0l-.548.547A3.374 3.374 0 0014 18.469V19a2 2 0 11-4 0v-.531c0-.895-.356-1.754-.988-2.386l-.548-.547z" />
  </svg>
);

// Icons
const CheckIcon = () => (
  <svg className="w-3 h-3" fill="none" stroke="currentColor" viewBox="0 0 24 24">
    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2.5} d="M5 13l4 4L19 7" />
  </svg>
);

const SpinnerIcon = () => (
  <svg className="w-3 h-3 animate-spin" viewBox="0 0 24 24">
    <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" fill="none" />
    <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z" />
  </svg>
);

const ErrorIcon = () => (
  <svg className="w-3 h-3" fill="none" stroke="currentColor" viewBox="0 0 24 24">
    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" />
  </svg>
);

const ChevronIcon = ({ isOpen }: { isOpen: boolean }) => (
  <svg className={`w-4 h-4 transition-transform duration-200 ${isOpen ? 'rotate-180' : ''}`} fill="none" stroke="currentColor" viewBox="0 0 24 24">
    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M19 9l-7 7-7-7" />
  </svg>
);

const ThinkingIcon = () => (
  <svg className="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.75} d="M9.663 17h4.673M12 3v1m6.364 1.636l-.707.707M21 12h-1M4 12H3m3.343-5.657l-.707-.707m2.828 9.9a5 5 0 117.072 0l-.548.547A3.374 3.374 0 0014 18.469V19a2 2 0 11-4 0v-.531c0-.895-.356-1.754-.988-2.386l-.548-.547z" />
  </svg>
);

// Tool icons with modern design
const toolIcons: Record<string, React.ReactElement> = {
  code_interpreter: (
    <svg className="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
      <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.75} d="M10 20l4-16m4 4l4 4-4 4M6 16l-4-4 4-4" />
    </svg>
  ),
  browser: (
    <svg className="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
      <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.75} d="M21 12a9 9 0 01-9 9m9-9a9 9 0 00-9-9m9 9H3m9 9a9 9 0 01-9-9m9 9c1.657 0 3-4.03 3-9s-1.343-9-3-9m0 18c-1.657 0-3-4.03-3-9s1.343-9 3-9m-9 9a9 9 0 019-9" />
    </svg>
  ),
  web_search: (
    <svg className="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
      <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.75} d="M21 21l-6-6m2-5a7 7 0 11-14 0 7 7 0 0114 0z" />
    </svg>
  ),
  file_operations: (
    <svg className="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
      <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.75} d="M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z" />
    </svg>
  ),
  web_deployment: (
    <svg className="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
      <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.75} d="M7 16a4 4 0 01-.88-7.903A5 5 0 1115.9 6L16 6a5 5 0 011 9.9M15 13l-3-3m0 0l-3 3m3-3v12" />
    </svg>
  ),
  image_generation: (
    <svg className="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
      <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.75} d="M4 16l4.586-4.586a2 2 0 012.828 0L16 16m-2-2l1.586-1.586a2 2 0 012.828 0L20 14m-6-6h.01M6 20h12a2 2 0 002-2V6a2 2 0 00-2-2H6a2 2 0 00-2 2v12a2 2 0 002 2z" />
    </svg>
  ),
  generate_image: (
    <svg className="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
      <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.75} d="M4 16l4.586-4.586a2 2 0 012.828 0L16 16m-2-2l1.586-1.586a2 2 0 012.828 0L20 14m-6-6h.01M6 20h12a2 2 0 002-2V6a2 2 0 00-2-2H6a2 2 0 00-2 2v12a2 2 0 002 2z" />
    </svg>
  ),
  video_generation: (
    <svg className="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
      <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.75} d="M15 10l4.553-2.276A1 1 0 0121 8.618v6.764a1 1 0 01-1.447.894L15 14M5 18h8a2 2 0 002-2V8a2 2 0 00-2-2H5a2 2 0 00-2 2v8a2 2 0 002 2z" />
    </svg>
  ),
  code_generation: (
    <svg className="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
      <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.75} d="M8 9l3 3-3 3m5 0h3M5 20h14a2 2 0 002-2V6a2 2 0 00-2-2H5a2 2 0 00-2 2v12a2 2 0 002 2z" />
    </svg>
  ),
  thinking: (
    <svg className="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
      <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.75} d="M9.663 17h4.673M12 3v1m6.364 1.636l-.707.707M21 12h-1M4 12H3m3.343-5.657l-.707-.707m2.828 9.9a5 5 0 117.072 0l-.548.547A3.374 3.374 0 0014 18.469V19a2 2 0 11-4 0v-.531c0-.895-.356-1.754-.988-2.386l-.548-.547z" />
    </svg>
  ),
};

function getToolIcon(toolName?: string) {
  if (!toolName) return <ThinkingIcon />;
  const normalizedName = toolName.toLowerCase().replace(/\s+/g, '_');
  return toolIcons[normalizedName] || (
    <svg className="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
      <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.75} d="M13 10V3L4 14h7v7l9-11h-7z" />
    </svg>
  );
}

function formatToolName(name: string): string {
  return name.replace(/_/g, ' ').replace(/\b\w/g, (c) => c.toUpperCase());
}

function formatDuration(ms: number, forceSeconds: boolean = false): string {
  // Always show at least 0.1s for completed tasks
  if (ms === 0 && forceSeconds) return '0.1s';
  if (ms < 1000) {
    if (forceSeconds) return `${(ms / 1000).toFixed(1)}s`;
    return `${ms}ms`;
  }
  if (ms < 60000) return `${(ms / 1000).toFixed(1)}s`;
  return `${Math.floor(ms / 60000)}m ${Math.round((ms % 60000) / 1000)}s`;
}

function eventsToSteps(events: StreamEvent[]): ExecutionStep[] {
  const steps: ExecutionStep[] = [];
  let stepCounter = 0;
  const toolStartTimes: Map<string, number> = new Map();
  const activeTools: Map<string, string> = new Map(); // toolName -> stepId (for deduplication)
  let hasInitialThinking = false;

  events.forEach((event, eventIndex) => {
    const now = Date.now();
    // Use event index as a proxy for time ordering
    const eventTime = now - (events.length - eventIndex) * 100; // Approximate timing
    
    switch (event.type) {
      case 'thinking':
        hasInitialThinking = true;
        steps.push({
          id: `thinking-${stepCounter++}`,
          name: event.data.content || 'Analyzing request...',
          status: 'completed',
          toolName: 'thinking',
          content: event.data.content,
          timestamp: new Date(eventTime),
        });
        break;
      case 'step': {
        const stepName = event.data.step_name || 'Processing';
        // Skip duplicate step events
        const existingStep = steps.find(s => s.name === stepName && s.status === 'running');
        if (!existingStep) {
          steps.push({
            id: `step-${stepCounter++}`,
            name: stepName,
            status: 'completed',
            toolName: event.data.step_name,
            content: event.data.content,
            timestamp: new Date(eventTime),
          });
        }
        break;
      }
      case 'tool_use': {
        const toolName = event.data.tool_name || 'tool';
        const toolUseId = event.data.tool_use_id || `tool-${toolName}-${stepCounter}`;
        
        // Check if this tool is already running (deduplication)
        // Use toolUseId if available, otherwise use toolName
        const dedupeKey = event.data.tool_use_id || toolName;
        
        if (activeTools.has(dedupeKey)) {
          // Tool already running, skip duplicate
          break;
        }
        
        const toolId = `tool-${stepCounter++}`;
        toolStartTimes.set(toolUseId, eventTime);
        activeTools.set(dedupeKey, toolId);
        
        // Generate a more descriptive name based on tool input
        let displayName = formatToolName(toolName);
        
        // Add context from tool input if available
        const toolInput = event.data.tool_input;
        if (toolInput) {
          if (toolName === 'web_search' && toolInput.query) {
            displayName = `Searching: "${toolInput.query}"`;
          } else if (toolName === 'browser' && toolInput.url) {
            displayName = `Browsing: ${toolInput.url}`;
          } else if ((toolName === 'image_generation' || toolName === 'generate_image') && toolInput.prompt) {
            const shortPrompt = toolInput.prompt.length > 40 
              ? toolInput.prompt.substring(0, 40) + '...' 
              : toolInput.prompt;
            displayName = `Generating image: "${shortPrompt}"`;
          } else if (toolName === 'code_interpreter' && toolInput.code) {
            displayName = `Running code`;
          } else if (toolName === 'file_operations') {
            if (toolInput.operation === 'write') {
              displayName = `Writing file: ${toolInput.filename || 'file'}`;
            } else if (toolInput.operation === 'read') {
              displayName = `Reading file: ${toolInput.filename || 'file'}`;
            }
          }
        }
        
        steps.push({
          id: toolId,
          name: displayName,
          status: 'running',
          toolName: toolName,
          content: toolInput ? JSON.stringify(toolInput, null, 2) : undefined,
          timestamp: new Date(eventTime),
        });
        break;
      }
      case 'tool_result': {
        // Find the matching tool_use step by tool_use_id
        const toolUseId = event.data.tool_use_id;
        let matchingStep = null;
        
        if (toolUseId) {
          // Find step by toolUseId
          for (const [key, stepId] of activeTools.entries()) {
            if (key === toolUseId || toolStartTimes.has(toolUseId)) {
              matchingStep = steps.find(s => s.id === stepId && s.status === 'running');
              if (matchingStep) {
                activeTools.delete(key);
                break;
              }
            }
          }
        }
        
        // Fallback to last running step
        if (!matchingStep) {
          matchingStep = [...steps].reverse().find((s) => s.status === 'running');
          if (matchingStep) {
            // Remove from activeTools
            for (const [key, stepId] of activeTools.entries()) {
              if (stepId === matchingStep.id) {
                activeTools.delete(key);
                break;
              }
            }
          }
        }
        
        if (matchingStep) {
          matchingStep.status = 'completed';
          const startTime = toolStartTimes.get(toolUseId || '');
          if (startTime) {
            matchingStep.duration = eventTime - startTime;
          }
        }
        break;
      }
      case 'text': {
        // Only add a "Generating response" step if we haven't shown any thinking yet
        // and this is the first text event
        if (!hasInitialThinking && steps.length === 0) {
          hasInitialThinking = true;
          steps.push({
            id: `response-${stepCounter++}`,
            name: 'Generating response...',
            status: 'running',
            toolName: 'thinking',
            timestamp: new Date(),
          });
        }
        break;
      }
      case 'complete': {
        // Mark any remaining running steps as completed
        steps.forEach((step) => {
          if (step.status === 'running') {
            step.status = 'completed';
          }
        });
        break;
      }
      case 'error': {
        const errorData = event.data.error;
        const errorMessage = typeof errorData === 'string' ? errorData : errorData?.message || 'Error occurred';
        steps.push({
          id: `error-${stepCounter++}`,
          name: errorMessage,
          status: 'error',
          content: typeof errorData === 'string' ? undefined : errorData?.details,
          timestamp: new Date(),
        });
        break;
      }
      // Browser events
      case 'browser_session_started':
        steps.push({
          id: `browser-${stepCounter++}`,
          name: 'Starting browser session...',
          status: 'running',
          toolName: 'browser',
          timestamp: new Date(),
        });
        break;
      case 'browser_action': {
        const action = event.data.action;
        const status = event.data.status;
        let actionName = 'Browser action';
        
        if (action === 'navigate') {
          actionName = `Navigating to ${event.data.url || 'page'}`;
        } else if (action === 'click') {
          actionName = `Clicking ${event.data.selector || 'element'}`;
        } else if (action === 'fill') {
          actionName = `Filling form field`;
        } else if (action === 'screenshot') {
          actionName = 'Taking screenshot';
        }
        
        if (status === 'started') {
          steps.push({
            id: `browser-action-${stepCounter++}`,
            name: actionName,
            status: 'running',
            toolName: 'browser',
            timestamp: new Date(),
          });
        } else if (status === 'completed' || status === 'error') {
          const lastBrowserStep = [...steps].reverse().find(
            (s) => s.toolName === 'browser' && s.status === 'running'
          );
          if (lastBrowserStep) {
            lastBrowserStep.status = status === 'error' ? 'error' : 'completed';
          }
        }
        break;
      }
      case 'browser_session_ended': {
        // Mark browser session as completed
        const browserStep = [...steps].reverse().find(
          (s) => s.toolName === 'browser' && s.status === 'running'
        );
        if (browserStep) {
          browserStep.status = 'completed';
        }
        break;
      }
    }
  });

  return steps;
}

function StepItem({ step, isLast, isCompact }: { step: ExecutionStep; isLast: boolean; isCompact?: boolean }) {
  const [isExpanded, setIsExpanded] = useState(false);

  const statusConfig = {
    pending: { bg: 'bg-slate-200', ring: 'ring-slate-100', icon: <div className="w-1.5 h-1.5 bg-slate-400 rounded-full" />, text: 'text-slate-500' },
    running: { bg: 'bg-indigo-500', ring: 'ring-indigo-100', icon: <SpinnerIcon />, text: 'text-indigo-600' },
    completed: { bg: 'bg-slate-600', ring: 'ring-slate-100', icon: <CheckIcon />, text: 'text-slate-600' },
    error: { bg: 'bg-red-500', ring: 'ring-red-100', icon: <ErrorIcon />, text: 'text-red-600' },
  };

  const config = statusConfig[step.status];

  if (isCompact) {
    return (
      <div className="flex items-center gap-2 py-1 animate-fade-in">
        <div className={`w-4 h-4 rounded-full flex items-center justify-center text-white ${config.bg}`}>
          {config.icon}
        </div>
        <span className="text-slate-400">
          {getToolIcon(step.toolName)}
        </span>
        <span className={`text-sm ${step.status === 'error' ? 'text-red-600' : 'text-slate-600'} truncate flex-1`}>
          {step.name}
        </span>
        {step.duration && step.duration > 0 && (
          <span className="text-xs text-slate-400">{formatDuration(step.duration)}</span>
        )}
        {step.status === 'running' && (
          <span className="text-xs text-indigo-500 animate-pulse">Running</span>
        )}
      </div>
    );
  }

  return (
    <div className="flex gap-2.5 animate-fade-in">
      {/* Timeline */}
      <div className="flex flex-col items-center">
        <div className={`w-5 h-5 rounded-full flex items-center justify-center text-white ${config.bg} transition-all`}>
          {config.icon}
        </div>
        {!isLast && (
          <div className={`w-px flex-1 mt-1.5 transition-colors ${step.status === 'completed' ? 'bg-slate-300' : 'bg-slate-200'}`} />
        )}
      </div>

      {/* Content */}
      <div className="flex-1 pb-3 min-w-0">
        <div className="flex items-center gap-1.5 flex-wrap">
          <span className="text-slate-400">
            {getToolIcon(step.toolName)}
          </span>
          <span className={`text-sm ${step.status === 'error' ? 'text-red-600' : 'text-slate-700'} truncate`}>
            {step.name}
          </span>
          {step.content && (
            <button
              onClick={() => setIsExpanded(!isExpanded)}
              className="p-0.5 text-slate-400 hover:text-slate-600 rounded transition-colors"
            >
              <ChevronIcon isOpen={isExpanded} />
            </button>
          )}
          <div className="flex-1" />
          {step.duration && step.duration > 0 && (
            <span className="text-xs text-slate-400">{formatDuration(step.duration)}</span>
          )}
          {step.status === 'running' && (
            <span className="text-xs text-indigo-500 animate-pulse">Running</span>
          )}
        </div>
        
        {isExpanded && step.content && (
          <div className="mt-2 p-2 bg-slate-50 rounded-lg text-xs font-mono text-slate-600 overflow-x-auto max-h-32 overflow-y-auto border border-slate-200">
            <pre className="whitespace-pre-wrap">{step.content}</pre>
          </div>
        )}
      </div>
    </div>
  );
}

export function ExecutionProgress({ events, isRunning, showWhenComplete = false, savedDurationMs }: ExecutionProgressProps) {
  const [isCollapsed, setIsCollapsed] = useState(false);
  const [elapsedTime, setElapsedTime] = useState(0);
  const [finalElapsedTime, setFinalElapsedTime] = useState(0);
  const startTimeRef = useRef<number | null>(null);
  
  // Convert events to steps, and mark all as completed if not running
  const steps = useMemo(() => {
    const result = eventsToSteps(events);
    
    // If task is no longer running, mark all running steps as completed
    if (!isRunning) {
      result.forEach((step) => {
        if (step.status === 'running') {
          step.status = 'completed';
        }
      });
    }
    
    return result;
  }, [events, isRunning]);

  // Track elapsed time while running
  useEffect(() => {
    if (isRunning) {
      // Start timing if not already started
      if (!startTimeRef.current) {
        startTimeRef.current = Date.now();
      }

      // Update elapsed time every 100ms
      const interval = setInterval(() => {
        if (startTimeRef.current) {
          const elapsed = Date.now() - startTimeRef.current;
          setElapsedTime(elapsed);
        }
      }, 100);

      return () => clearInterval(interval);
    } else {
      // Task completed - save the final elapsed time once
      if (startTimeRef.current && finalElapsedTime === 0) {
        const finalTime = Date.now() - startTimeRef.current;
        setFinalElapsedTime(finalTime);
        startTimeRef.current = null;
      }
    }
  }, [isRunning, finalElapsedTime]); // Removed elapsedTime from dependencies

  // Don't show if no steps and not running (unless showWhenComplete is true)
  if (steps.length === 0 && !isRunning) return null;
  
  // Hide after completion unless showWhenComplete is true
  if (!isRunning && !showWhenComplete && steps.length === 0) return null;

  const completedCount = steps.filter((s) => s.status === 'completed').length;
  
  // Use savedDurationMs for historical messages, finalElapsedTime for just-completed tasks, or live elapsedTime
  const displayTime = isRunning 
    ? elapsedTime 
    : (savedDurationMs !== undefined ? savedDurationMs : finalElapsedTime);

  return (
    <div className="bg-slate-50/50 rounded-xl overflow-hidden animate-fade-in">
      {/* Header */}
      <button
        onClick={() => setIsCollapsed(!isCollapsed)}
        className="w-full flex items-center justify-between px-3 py-2.5 hover:bg-slate-100/50 transition-colors"
      >
        <div className="flex items-center gap-2.5">
          {isRunning ? (
            <div className="w-7 h-7 rounded-lg bg-indigo-500/10 flex items-center justify-center">
              <svg className="w-4 h-4 text-indigo-500 animate-spin" viewBox="0 0 24 24">
                <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" fill="none" />
                <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4z" />
              </svg>
            </div>
          ) : (
            <div className="w-7 h-7 rounded-lg bg-slate-500/10 flex items-center justify-center text-slate-500">
              <BrainIcon />
            </div>
          )}
          <div className="text-left">
            <p className="text-sm font-medium text-slate-700">
              {isRunning ? 'Thinking...' : 'Completed'}
            </p>
          </div>
        </div>
        <div className="flex items-center gap-2">
          {/* Time display */}
          <span className="text-xs text-slate-400">
            {formatDuration(displayTime, !isRunning)}
          </span>
          {/* Step counter */}
          <span className="text-xs text-slate-400 px-1.5 py-0.5 bg-slate-200/50 rounded">
            {completedCount}/{steps.length}
          </span>
          <ChevronIcon isOpen={!isCollapsed} />
        </div>
      </button>

      {/* Progress bar */}
      {isRunning && (
        <div className="px-3 pb-2">
          <div className="h-1 bg-slate-200 rounded-full overflow-hidden">
            <div 
              className="h-full bg-indigo-500 rounded-full transition-all duration-300" 
              style={{ width: `${Math.max(5, (completedCount / Math.max(steps.length, 1)) * 100)}%` }} 
            />
          </div>
        </div>
      )}

      {/* Steps list */}
      {!isCollapsed && steps.length > 0 && (
        <div className="px-3 pb-3 border-t border-slate-200/50">
          <div className="pt-2.5 max-h-60 overflow-y-auto">
            {steps.length <= 6 ? (
              // Show full timeline for few steps
              steps.map((step, index) => (
                <StepItem key={step.id} step={step} isLast={index === steps.length - 1} />
              ))
            ) : (
              // Show compact view for many steps
              <div className="space-y-0">
                {steps.map((step) => (
                  <StepItem key={step.id} step={step} isLast={false} isCompact={true} />
                ))}
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
