import { useEffect, useRef } from 'react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';

interface AgentOutputWindowProps {
  reasoning: string[];
}

/**
 * AgentOutputWindow Component
 * 
 * Displays the agent's reasoning and output alongside the browser view.
 * Shows what the agent is thinking and doing with markdown formatting.
 * 
 * Requirements: 4.1, 4.2, 4.5, 4.6
 */
export function AgentOutputWindow({ reasoning }: AgentOutputWindowProps) {
  const containerRef = useRef<HTMLDivElement>(null);

  // Requirement 4.6: Auto-scroll to show the latest output
  useEffect(() => {
    if (containerRef.current) {
      containerRef.current.scrollTop = containerRef.current.scrollHeight;
    }
  }, [reasoning]);

  return (
    <div
      className="agent-output-window"
      style={{
        border: '1px solid #e5e7eb',
        borderRadius: '0.5rem',
        overflow: 'hidden',
        backgroundColor: 'white',
        marginBottom: '1rem',
      }}
    >
      {/* Requirement 4.1: Header */}
      <div
        className="header"
        style={{
          display: 'flex',
          alignItems: 'center',
          gap: '0.5rem',
          padding: '1rem',
          borderBottom: '1px solid #e5e7eb',
          backgroundColor: '#f9fafb',
        }}
      >
        <span style={{ fontSize: '1.25rem' }}>✨</span>
        <span style={{ fontWeight: 600, fontSize: '1rem', color: '#111827' }}>
          Agent Output Window
        </span>
      </div>

      {/* Requirement 4.2: Agent reasoning and observations display */}
      <div
        ref={containerRef}
        className="content"
        style={{
          padding: '1rem',
          maxHeight: '400px',
          overflowY: 'auto',
          backgroundColor: 'white',
        }}
      >
        {reasoning.length === 0 ? (
          <div
            style={{
              textAlign: 'center',
              color: '#6b7280',
              padding: '2rem',
            }}
          >
            <p style={{ fontSize: '0.875rem' }}>
              Agent output will appear here...
            </p>
          </div>
        ) : (
          <div style={{ display: 'flex', flexDirection: 'column', gap: '1rem' }}>
            {reasoning.map((text, i) => (
              <div
                key={i}
                className="reasoning-item"
                style={{
                  padding: '0.75rem',
                  backgroundColor: '#f9fafb',
                  borderLeft: '3px solid #3b82f6',
                  borderRadius: '0.375rem',
                }}
              >
                {/* Requirement 4.5: Markdown formatting for better readability */}
                <div className="prose prose-sm max-w-none">
                  <ReactMarkdown
                    remarkPlugins={[remarkGfm]}
                    components={{
                      // Custom styling for inline code
                      code: ({ className, children, ...props }) => {
                        const isInline = !className;
                        if (isInline) {
                          return (
                            <code
                              style={{
                                padding: '0.125rem 0.25rem',
                                backgroundColor: '#e5e7eb',
                                borderRadius: '0.25rem',
                                fontSize: '0.875em',
                                fontFamily: 'monospace',
                              }}
                              {...props}
                            >
                              {children}
                            </code>
                          );
                        }
                        return (
                          <code className={className} {...props}>
                            {children}
                          </code>
                        );
                      },
                      // Custom styling for code blocks
                      pre: ({ children }) => (
                        <pre
                          style={{
                            padding: '0.75rem',
                            backgroundColor: '#1f2937',
                            color: '#f3f4f6',
                            borderRadius: '0.375rem',
                            overflowX: 'auto',
                            fontSize: '0.875rem',
                            fontFamily: 'monospace',
                          }}
                        >
                          {children}
                        </pre>
                      ),
                      // Custom styling for links
                      a: ({ href, children }) => (
                        <a
                          href={href}
                          target="_blank"
                          rel="noopener noreferrer"
                          style={{
                            color: '#3b82f6',
                            textDecoration: 'underline',
                          }}
                        >
                          {children}
                        </a>
                      ),
                      // Custom styling for paragraphs
                      p: ({ children }) => (
                        <p
                          style={{
                            margin: '0.5rem 0',
                            lineHeight: '1.5',
                            color: '#374151',
                          }}
                        >
                          {children}
                        </p>
                      ),
                      // Custom styling for lists
                      ul: ({ children }) => (
                        <ul
                          style={{
                            margin: '0.5rem 0',
                            paddingLeft: '1.5rem',
                            color: '#374151',
                          }}
                        >
                          {children}
                        </ul>
                      ),
                      ol: ({ children }) => (
                        <ol
                          style={{
                            margin: '0.5rem 0',
                            paddingLeft: '1.5rem',
                            color: '#374151',
                          }}
                        >
                          {children}
                        </ol>
                      ),
                      // Custom styling for headings
                      h1: ({ children }) => (
                        <h1
                          style={{
                            fontSize: '1.25rem',
                            fontWeight: 700,
                            margin: '0.75rem 0 0.5rem',
                            color: '#111827',
                          }}
                        >
                          {children}
                        </h1>
                      ),
                      h2: ({ children }) => (
                        <h2
                          style={{
                            fontSize: '1.125rem',
                            fontWeight: 600,
                            margin: '0.75rem 0 0.5rem',
                            color: '#111827',
                          }}
                        >
                          {children}
                        </h2>
                      ),
                      h3: ({ children }) => (
                        <h3
                          style={{
                            fontSize: '1rem',
                            fontWeight: 600,
                            margin: '0.5rem 0',
                            color: '#111827',
                          }}
                        >
                          {children}
                        </h3>
                      ),
                    }}
                  >
                    {text}
                  </ReactMarkdown>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
