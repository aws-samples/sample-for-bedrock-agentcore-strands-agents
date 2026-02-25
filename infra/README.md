# Zmead Infrastructure (AWS CDK)

## Architecture

```
                    ┌─────────────────────────────────────────────────────────┐
                    │                      CloudFront                          │
                    │              (zmead.com, www.zmead.com)                  │
                    └─────────────────────────┬───────────────────────────────┘
                                              │
                                              ▼
                    ┌─────────────────────────────────────────────────────────┐
                    │                    S3 (Frontend)                         │
                    │                   Static Assets                          │
                    └─────────────────────────────────────────────────────────┘

                    ┌─────────────────────────────────────────────────────────┐
                    │                         ALB                              │
                    │                  (api.zmead.com)                         │
                    │              HTTPS + WebSocket Support                   │
                    └─────────────────────────┬───────────────────────────────┘
                                              │
                                              ▼
┌───────────────────────────────────────────────────────────────────────────────┐
│                                    VPC                                         │
│  ┌─────────────────────────────────────────────────────────────────────────┐  │
│  │                         Private Subnet                                   │  │
│  │  ┌─────────────┐    ┌─────────────┐    ┌─────────────┐                  │  │
│  │  │   ECS       │    │   MySQL     │    │   Redis     │                  │  │
│  │  │  Fargate    │───▶│   8.4 LTS   │    │   7.1       │                  │  │
│  │  │  (Backend)  │───▶│             │    │             │                  │  │
│  │  └─────────────┘    └─────────────┘    └─────────────┘                  │  │
│  └─────────────────────────────────────────────────────────────────────────┘  │
└───────────────────────────────────────────────────────────────────────────────┘
```

## Stack Components

| Component | Service | Version/Config |
|-----------|---------|----------------|
| Frontend | CloudFront + S3 | HTTP/2+3, OAC |
| Backend | ECS Fargate | 512 CPU, 1GB RAM |
| Database | RDS MySQL | 8.4.7 LTS |
| Cache | ElastiCache Redis | 7.1 |
| Load Balancer | ALB | WebSocket (1h timeout) |
| SSL | ACM | *.zmead.com |

## Prerequisites

1. AWS CLI configured with appropriate credentials
2. Node.js 18+
3. Docker (for building backend image)
4. ACM certificates created:
   - `*.zmead.com` in **us-east-1** (for CloudFront)
   - `*.zmead.com` in **us-west-2** (for ALB)

## Deployment

### First Time Setup

```bash
cd infra
npm install

# Deploy all infrastructure
./deploy.sh infra

# Deploy frontend (after infra is ready)
./deploy.sh frontend
```

### Daily Operations

```bash
# Update frontend only (fast, ~1 min)
./deploy.sh frontend

# Update backend (rolling deployment, ~5 min)
./deploy.sh backend

# Check current status
./deploy.sh status
```

### Full Redeployment

```bash
# Deploy everything
./deploy.sh all
```

## DNS Configuration

After deployment, configure these DNS records:

| Record | Type | Value |
|--------|------|-------|
| zmead.com | CNAME | `<CloudFront Domain>` |
| www.zmead.com | CNAME | `<CloudFront Domain>` |
| api.zmead.com | CNAME | `<ALB Domain>` |

Run `./deploy.sh status` to get the actual domain values.

## Troubleshooting

### CloudFront Domain Conflict

If you see "DNS record points to another CloudFront distribution":
1. Delete the CNAME records from your DNS provider
2. Wait for DNS propagation (few minutes)
3. Redeploy: `./deploy.sh infra`
4. After success, recreate CNAME records

### ECS Task Fails with "exec format error"

This is a CPU architecture mismatch (ARM vs x86). The CDK is configured to build linux/amd64 images. If it persists:
```bash
rm -rf cdk.out
./deploy.sh infra
```

### Stack in ROLLBACK_FAILED State

Usually caused by RDS deletion protection. Fix:
```bash
# Disable deletion protection
aws rds modify-db-instance --db-instance-identifier <instance-id> --no-deletion-protection --region us-west-2

# Delete the instance
aws rds delete-db-instance --db-instance-identifier <instance-id> --skip-final-snapshot --region us-west-2

# Delete the stack
aws cloudformation delete-stack --stack-name ZmeadStack --region us-west-2

# Wait and redeploy
./deploy.sh infra
```

### Check ECS Logs

```bash
# Find log groups
aws logs describe-log-groups --region us-west-2 --query "logGroups[?contains(logGroupName, 'Backend')].logGroupName"

# View recent logs
aws logs filter-log-events --log-group-name "<log-group>" --region us-west-2 --limit 50
```

## Costs (Estimated)

| Service | Monthly Cost |
|---------|--------------|
| NAT Gateway | ~$32 |
| RDS t4g.micro | ~$12 |
| ElastiCache t4g.micro | ~$12 |
| ECS Fargate (512 CPU) | ~$15 |
| ALB | ~$16 |
| CloudFront | ~$1 (low traffic) |
| **Total** | **~$88/month** |

## Production Checklist

Before going to production:

- [ ] Enable RDS deletion protection: `deletionProtection: true`
- [ ] Change RDS removal policy: `removalPolicy: cdk.RemovalPolicy.SNAPSHOT`
- [ ] Enable Multi-AZ for RDS
- [ ] Increase ECS desired count for HA
- [ ] Set up CloudWatch alarms
- [ ] Configure WAF for ALB
- [ ] Rotate secrets (JWT, OAuth credentials)
