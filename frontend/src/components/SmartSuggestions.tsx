/**
 * SmartSuggestions - Context-aware quick action suggestions
 *
 * Dynamically generates action buttons based on conversation context
 */

import React, { useMemo } from 'react';

export interface Suggestion {
  id: string;
  label: string;
  icon: string;
  prompt: string;
  category: 'data' | 'content' | 'web' | 'file' | 'general';
}

interface SmartSuggestionsProps {
  context?: {
    hasFiles?: boolean;
    hasImages?: boolean;
    hasCode?: boolean;
    hasData?: boolean;
    lastTool?: string;
    keywords?: string[];
  };
  onSuggestionClick: (prompt: string) => void;
  maxSuggestions?: number;
}

// Predefined suggestion templates
const suggestionTemplates: Suggestion[] = [
  // Data analysis
  {
    id: 'analyze-data',
    label: 'Analyze Data',
    icon: '📊',
    prompt: 'Analyze the data and provide key insights',
    category: 'data',
  },
  {
    id: 'create-chart',
    label: 'Create Chart',
    icon: '📈',
    prompt: 'Create a visualization chart for this data',
    category: 'data',
  },
  {
    id: 'summarize-stats',
    label: 'Statistics',
    icon: '🔢',
    prompt: 'Calculate statistical summary of the data',
    category: 'data',
  },

  // Content creation
  {
    id: 'write-doc',
    label: 'Write Document',
    icon: '📝',
    prompt: 'Write a detailed document about',
    category: 'content',
  },
  {
    id: 'summarize',
    label: 'Summarize',
    icon: '📋',
    prompt: 'Summarize the key points',
    category: 'content',
  },
  {
    id: 'improve-text',
    label: 'Improve Text',
    icon: '✨',
    prompt: 'Improve and refine this text',
    category: 'content',
  },

  // Web operations
  {
    id: 'web-search',
    label: 'Web Search',
    icon: '🔍',
    prompt: 'Search the web for information about',
    category: 'web',
  },
  {
    id: 'browse-site',
    label: 'Browse Site',
    icon: '🌐',
    prompt: 'Navigate to and extract information from',
    category: 'web',
  },
  {
    id: 'create-website',
    label: 'Create Website',
    icon: '🎨',
    prompt: 'Create a simple website for',
    category: 'web',
  },

  // File operations
  {
    id: 'create-pdf',
    label: 'Create PDF',
    icon: '📄',
    prompt: 'Generate a PDF document',
    category: 'file',
  },
  {
    id: 'generate-image',
    label: 'Generate Image',
    icon: '🖼️',
    prompt: 'Generate an image of',
    category: 'file',
  },
  {
    id: 'organize-files',
    label: 'Organize Files',
    icon: '📁',
    prompt: 'Help me organize these files',
    category: 'file',
  },

  // General
  {
    id: 'explain',
    label: 'Explain',
    icon: '💡',
    prompt: 'Explain in simple terms',
    category: 'general',
  },
  {
    id: 'brainstorm',
    label: 'Brainstorm',
    icon: '🧠',
    prompt: 'Help me brainstorm ideas for',
    category: 'general',
  },
  {
    id: 'plan-project',
    label: 'Plan Project',
    icon: '📅',
    prompt: 'Create a project plan for',
    category: 'general',
  },
];

const getCategoryColor = (category: Suggestion['category']): string => {
  switch (category) {
    case 'data':
      return '#3b82f6';
    case 'content':
      return '#8b5cf6';
    case 'web':
      return '#10b981';
    case 'file':
      return '#f59e0b';
    case 'general':
      return '#6b7280';
    default:
      return '#9ca3af';
  }
};

export const SmartSuggestions: React.FC<SmartSuggestionsProps> = ({
  context = {},
  onSuggestionClick,
  maxSuggestions = 6,
}) => {
  // Filter and rank suggestions based on context
  const relevantSuggestions = useMemo(() => {
    const scored: Array<{ suggestion: Suggestion; score: number }> = suggestionTemplates.map(
      suggestion => {
        let score = 0;

        // Score based on context
        if (context.hasData && suggestion.category === 'data') score += 10;
        if (context.hasFiles && suggestion.category === 'file') score += 8;
        if (context.hasCode && suggestion.id === 'explain') score += 7;
        if (context.hasImages && suggestion.id === 'generate-image') score += 5;

        // Score based on last tool used
        if (context.lastTool) {
          if (context.lastTool === 'web_search' && suggestion.category === 'web') score += 5;
          if (context.lastTool === 'code_interpreter' && suggestion.category === 'data') score += 5;
          if (context.lastTool === 'browser' && suggestion.id === 'create-website') score += 7;
        }

        // Score based on keywords
        if (context.keywords && context.keywords.length > 0) {
          context.keywords.forEach(keyword => {
            const lowerKeyword = keyword.toLowerCase();
            const lowerPrompt = suggestion.prompt.toLowerCase();
            if (lowerPrompt.includes(lowerKeyword)) score += 3;
          });
        }

        // Default relevance
        if (score === 0) {
          // Show general suggestions by default
          if (suggestion.category === 'general') score = 2;
          else score = 1;
        }

        return { suggestion, score };
      }
    );

    // Sort by score and take top N
    return scored
      .sort((a, b) => b.score - a.score)
      .slice(0, maxSuggestions)
      .map(item => item.suggestion);
  }, [context, maxSuggestions]);

  if (relevantSuggestions.length === 0) {
    return null;
  }

  return (
    <div className="smart-suggestions">
      <div className="suggestions-header">
        <span className="header-icon">💡</span>
        <span className="header-text">Quick Actions</span>
      </div>

      <div className="suggestions-grid">
        {relevantSuggestions.map(suggestion => (
          <button
            key={suggestion.id}
            className="suggestion-btn"
            onClick={() => onSuggestionClick(suggestion.prompt)}
            style={{ borderColor: getCategoryColor(suggestion.category) }}
          >
            <span className="suggestion-icon">{suggestion.icon}</span>
            <span className="suggestion-label">{suggestion.label}</span>
          </button>
        ))}
      </div>

      <style>{`
        .smart-suggestions {
          padding: 12px 16px;
          background: #f9fafb;
          border-top: 1px solid #e5e7eb;
        }

        .suggestions-header {
          display: flex;
          align-items: center;
          gap: 6px;
          margin-bottom: 12px;
          font-size: 13px;
          font-weight: 600;
          color: #6b7280;
        }

        .header-icon {
          font-size: 16px;
        }

        .suggestions-grid {
          display: grid;
          grid-template-columns: repeat(auto-fill, minmax(140px, 1fr));
          gap: 8px;
        }

        .suggestion-btn {
          display: flex;
          flex-direction: column;
          align-items: center;
          gap: 6px;
          padding: 12px 8px;
          background: white;
          border: 2px solid transparent;
          border-radius: 8px;
          cursor: pointer;
          transition: all 0.2s;
          font-size: 13px;
          font-weight: 500;
          color: #374151;
        }

        .suggestion-btn:hover {
          background: #f3f4f6;
          transform: translateY(-2px);
          box-shadow: 0 2px 4px rgba(0, 0, 0, 0.1);
        }

        .suggestion-icon {
          font-size: 24px;
        }

        .suggestion-label {
          text-align: center;
          line-height: 1.3;
        }

        @media (max-width: 768px) {
          .suggestions-grid {
            grid-template-columns: repeat(auto-fill, minmax(100px, 1fr));
          }

          .suggestion-btn {
            padding: 10px 6px;
            font-size: 12px;
          }

          .suggestion-icon {
            font-size: 20px;
          }
        }
      `}</style>
    </div>
  );
};
