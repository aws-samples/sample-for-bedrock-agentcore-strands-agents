# Reserved Instance & Savings Plan Evaluation Guide

## RI vs SP Selection Matrix

| Scenario | Recommendation | Reason |
|----------|---------------|--------|
| Stable EC2 workloads | Standard RI | Highest discount (up to 72%) |
| Flexible instance type needs | Compute SP | Cross-instance-family flexibility |
| EC2-only usage | EC2 Instance SP | Higher discount than Compute SP |
| Multi-service mix | Compute SP | Covers EC2 + Fargate + Lambda |

## Evaluation Steps

1. Analyze usage patterns over the past 30-90 days
2. Identify stable baseline vs elastic peak usage
3. Recommend RI/SP for baseline, keep On-Demand or Spot for peaks
4. Calculate expected savings and payback period
