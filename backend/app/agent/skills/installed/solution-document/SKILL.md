---
name: solution-document
description: Technical solution document generation workflow with templates, architecture diagram integration, and document structure guidelines
tools:
  - architecture_diagram
  - aws_pricing
  - content_review
---

# Technical Solution Document Generation

## Workflow

1. **Requirements Understanding**: Clarify customer business needs and technical constraints
2. **Architecture Design**: Use `generate_diagram` to create architecture diagrams
3. **Document Writing**: Fill in content following the template structure
4. **Content Review**: Use `review_content` to check for sensitive information
5. **Delivery**: Generate Markdown/HTML document

## Document Structure

1. Executive Summary
2. Business Requirements Analysis
3. Technical Architecture Design (with diagrams)
4. AWS Service Selection and Rationale
5. Security and Compliance Design
6. Cost Estimation
7. Implementation Plan and Milestones
8. Risk Assessment

## Referenced Tools
- `generate_diagram`: Generate architecture diagrams
- `query_price`: Cost estimation
- `review_content`: Pre-publish review
- `search`: Search best practices
- `create_file`: Generate document
