---
name: competitor-analysis
description: Competitive benchmarking workflow with cloud provider product mapping and comparison report templates
tools:
  - competitor_mapping
  - aws_pricing
---

# Competitive Benchmarking Analysis

## Analysis Process

1. **Requirements Confirmation**: Clarify the customer's current cloud provider and products
2. **Product Mapping**: Use `map_competitor` tool to find AWS equivalent products
3. **Deep Comparison**: Use `search` tool to get latest feature comparisons
4. **Advantage Summary**: Summarize AWS differentiators
5. **Report Generation**: Output structured comparison report

## Comparison Dimensions

- Feature coverage
- Performance metrics (latency, throughput)
- Pricing model comparison
- Ecosystem and integration capabilities
- Compliance certification coverage
- Global infrastructure footprint

## Referenced Tools
- `map_competitor`: Query competitor-to-AWS product mapping
- `search`: Search latest comparison information
- `query_price`: Get AWS pricing for comparison
- `create_file`: Generate comparison report
