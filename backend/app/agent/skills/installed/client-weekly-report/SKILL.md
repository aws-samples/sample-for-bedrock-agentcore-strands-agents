---
name: client-weekly-report
description: Client weekly report workflow — summarize work by client with this week's progress and next week's plan
---

# Client Weekly Report

## Workflow

1. **Data Collection**: Use `get_weekly_summary` to get this week's task summary
2. **Group by Client**: Organize progress and to-dos per client
3. **Add Context**: Use `search_knowledge` to find related knowledge entries
4. **Generate Report**: Output weekly report document from template

## Report Structure

- Completed items this week (grouped by client)
- In-progress items and status
- Next week's plan
- Risks and coordination needs
- Key metrics

## Referenced Tools
- `get_weekly_summary`: Get weekly task summary
- `list_tasks`: Query task details
- `search_knowledge`: Search related knowledge
- `create_file`: Generate report file
