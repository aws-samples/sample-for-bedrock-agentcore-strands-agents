/**
 * TaskDependencyGraph - Dependency graph visualization
 *
 * Displays subtasks as nodes with dependency connections
 */

import React, { useEffect, useRef } from 'react';
import type { SubTask } from './TaskPlanView';

interface TaskDependencyGraphProps {
  subtasks: SubTask[];
  onSubtaskClick?: (subtask: SubTask) => void;
}

interface GraphNode {
  id: string;
  subtask: SubTask;
  x: number;
  y: number;
  level: number;
}

interface GraphEdge {
  from: string;
  to: string;
}

// Build dependency graph with levels
const buildGraph = (subtasks: SubTask[]): { nodes: GraphNode[]; edges: GraphEdge[] } => {
  const nodes: GraphNode[] = [];
  const edges: GraphEdge[] = [];
  const levelMap = new Map<string, number>();

  // Calculate levels using topological sort
  const calculateLevels = () => {
    const inDegree = new Map<string, number>();
    const adjacencyList = new Map<string, string[]>();

    // Initialize
    subtasks.forEach(st => {
      inDegree.set(st.id, st.dependencies.length);
      adjacencyList.set(st.id, []);
    });

    // Build adjacency list
    subtasks.forEach(st => {
      st.dependencies.forEach(depId => {
        const deps = adjacencyList.get(depId) || [];
        deps.push(st.id);
        adjacencyList.set(depId, deps);
      });
    });

    // BFS to assign levels
    const queue: string[] = [];
    subtasks.forEach(st => {
      if (st.dependencies.length === 0) {
        queue.push(st.id);
        levelMap.set(st.id, 0);
      }
    });

    while (queue.length > 0) {
      const nodeId = queue.shift()!;
      const currentLevel = levelMap.get(nodeId) || 0;

      const children = adjacencyList.get(nodeId) || [];
      children.forEach(childId => {
        const deg = inDegree.get(childId)! - 1;
        inDegree.set(childId, deg);

        if (deg === 0) {
          queue.push(childId);
          levelMap.set(childId, currentLevel + 1);
        }
      });
    }
  };

  calculateLevels();

  // Calculate positions
  const nodesPerLevel = new Map<number, number>();

  // Count nodes per level
  levelMap.forEach((level) => {
    nodesPerLevel.set(level, (nodesPerLevel.get(level) || 0) + 1);
  });

  const levelIndices = new Map<number, number>();
  const nodeWidth = 180;
  const nodeHeight = 80;
  const horizontalGap = 60;
  const verticalGap = 100;

  subtasks.forEach(subtask => {
    const level = levelMap.get(subtask.id) || 0;
    const index = levelIndices.get(level) || 0;
    levelIndices.set(level, index + 1);

    const nodesInLevel = nodesPerLevel.get(level) || 1;
    const totalWidth = nodesInLevel * nodeWidth + (nodesInLevel - 1) * horizontalGap;

    nodes.push({
      id: subtask.id,
      subtask,
      x: index * (nodeWidth + horizontalGap) - totalWidth / 2 + 400,
      y: level * (nodeHeight + verticalGap) + 50,
      level,
    });

    // Create edges
    subtask.dependencies.forEach(depId => {
      edges.push({ from: depId, to: subtask.id });
    });
  });

  return { nodes, edges };
};

const getNodeColor = (status: SubTask['status']): { bg: string; border: string; text: string } => {
  switch (status) {
    case 'completed':
      return { bg: '#d1fae5', border: '#10b981', text: '#065f46' };
    case 'failed':
      return { bg: '#fee2e2', border: '#ef4444', text: '#991b1b' };
    case 'running':
      return { bg: '#dbeafe', border: '#3b82f6', text: '#1e40af' };
    case 'pending':
      return { bg: '#f3f4f6', border: '#9ca3af', text: '#4b5563' };
    default:
      return { bg: '#f3f4f6', border: '#d1d5db', text: '#6b7280' };
  }
};

export const TaskDependencyGraph: React.FC<TaskDependencyGraphProps> = ({
  subtasks,
  onSubtaskClick,
}) => {
  const svgRef = useRef<SVGSVGElement>(null);
  const containerRef = useRef<HTMLDivElement>(null);

  const { nodes, edges } = buildGraph(subtasks);

  // Calculate SVG dimensions
  const maxX = Math.max(...nodes.map(n => n.x)) + 200;
  const maxY = Math.max(...nodes.map(n => n.y)) + 100;

  useEffect(() => {
    // Center the graph on mount
    if (containerRef.current) {
      const container = containerRef.current;
      container.scrollLeft = (container.scrollWidth - container.clientWidth) / 2;
    }
  }, []);

  return (
    <div ref={containerRef} className="dependency-graph">
      <svg
        ref={svgRef}
        width={maxX}
        height={maxY}
        className="graph-svg"
      >
        {/* Draw edges */}
        <g className="edges">
          {edges.map((edge, index) => {
            const fromNode = nodes.find(n => n.id === edge.from);
            const toNode = nodes.find(n => n.id === edge.to);

            if (!fromNode || !toNode) return null;

            const x1 = fromNode.x + 90;
            const y1 = fromNode.y + 40;
            const x2 = toNode.x + 90;
            const y2 = toNode.y;

            // Calculate control points for curved line
            const midY = (y1 + y2) / 2;

            return (
              <g key={`edge-${index}`}>
                <path
                  d={`M ${x1} ${y1} C ${x1} ${midY}, ${x2} ${midY}, ${x2} ${y2}`}
                  stroke="#9ca3af"
                  strokeWidth="2"
                  fill="none"
                  markerEnd="url(#arrowhead)"
                />
              </g>
            );
          })}
        </g>

        {/* Arrow marker definition */}
        <defs>
          <marker
            id="arrowhead"
            markerWidth="10"
            markerHeight="10"
            refX="5"
            refY="3"
            orient="auto"
          >
            <polygon
              points="0 0, 10 3, 0 6"
              fill="#9ca3af"
            />
          </marker>
        </defs>

        {/* Draw nodes */}
        <g className="nodes">
          {nodes.map(node => {
            const colors = getNodeColor(node.subtask.status);

            return (
              <g
                key={node.id}
                transform={`translate(${node.x}, ${node.y})`}
                onClick={() => onSubtaskClick?.(node.subtask)}
                style={{ cursor: 'pointer' }}
              >
                {/* Node rectangle */}
                <rect
                  width="180"
                  height="80"
                  rx="8"
                  fill={colors.bg}
                  stroke={colors.border}
                  strokeWidth="2"
                />

                {/* Node content */}
                <foreignObject width="180" height="80">
                  <div className="node-content" style={{ color: colors.text }}>
                    <div className="node-id">{node.subtask.id}</div>
                    <div className="node-tool">{node.subtask.tool_name}</div>
                    <div className="node-status">{node.subtask.status}</div>
                  </div>
                </foreignObject>
              </g>
            );
          })}
        </g>
      </svg>

      <style>{`
        .dependency-graph {
          width: 100%;
          height: 500px;
          overflow: auto;
          border: 1px solid #e5e7eb;
          border-radius: 8px;
          background: #f9fafb;
        }

        .graph-svg {
          display: block;
        }

        :global(.node-content) {
          padding: 8px;
          height: 100%;
          display: flex;
          flex-direction: column;
          justify-content: center;
          align-items: center;
          text-align: center;
        }

        :global(.node-id) {
          font-size: 11px;
          font-weight: 600;
          font-family: 'Monaco', 'Courier New', monospace;
          margin-bottom: 4px;
        }

        :global(.node-tool) {
          font-size: 12px;
          font-weight: 500;
          margin-bottom: 4px;
        }

        :global(.node-status) {
          font-size: 10px;
          text-transform: uppercase;
          font-weight: 600;
          opacity: 0.8;
        }

        .edges path {
          transition: stroke 0.2s;
        }

        .edges path:hover {
          stroke: #3b82f6;
          stroke-width: 3;
        }

        .nodes g:hover rect {
          filter: brightness(0.95);
        }
      `}</style>
    </div>
  );
};
