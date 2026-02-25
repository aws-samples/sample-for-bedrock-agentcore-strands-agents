---
name: html-presentation
description: HTML slide creation workflow using reveal.js to generate interactive presentations
---

# HTML Presentation Creation

## Workflow

1. **Content Planning**: Define presentation topic, target audience, and key messages
2. **Structure Design**: Plan slide order and key points per slide
3. **Code Generation**: Use `generate` tool to create reveal.js HTML
4. **Deployment**: Use `deploy` tool to publish to the web

## reveal.js Template Guidelines

- Load reveal.js via CDN (no local installation needed)
- Each `<section>` is one slide
- Supports vertical slides (nested sections)
- Supports Markdown content (data-markdown attribute)
- Built-in themes: black, white, league, beige, sky, night, serif, simple, solarized

## Visual Design Guidelines

- No more than 5 bullet points per slide
- Use large fonts (minimum 24px)
- Use inline SVG for architecture diagrams
- Use highlight.js for code snippets
- Use appropriate transition animations (fade, slide, convex)

## Referenced Tools
- `generate`: Generate HTML code
- `deploy`: Deploy to the web
- `generate_diagram`: Generate architecture diagrams (embeddable in slides)
