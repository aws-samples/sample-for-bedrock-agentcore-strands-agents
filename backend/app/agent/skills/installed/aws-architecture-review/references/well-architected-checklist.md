# Well-Architected Checklist

## 1. Operational Excellence
- [ ] Infrastructure as Code (CloudFormation/CDK/Terraform) in place
- [ ] CloudWatch alarms configured
- [ ] Automated deployment pipeline set up
- [ ] Runbooks and incident response procedures documented

## 2. Security
- [ ] Least privilege principle followed (IAM)
- [ ] Encryption at rest enabled (S3 SSE, EBS encryption)
- [ ] Encryption in transit enabled (TLS 1.2+)
- [ ] VPC security groups and NACLs configured
- [ ] CloudTrail and GuardDuty enabled

## 3. Reliability
- [ ] Deployed across multiple Availability Zones
- [ ] Auto-scaling policies in place
- [ ] Backup and recovery strategy defined
- [ ] RTO and RPO clearly defined

## 4. Performance Efficiency
- [ ] Instance types match workload requirements
- [ ] Caching in use (ElastiCache/CloudFront)
- [ ] Database engine and instance type properly selected

## 5. Cost Optimization
- [ ] Reserved Instances / Savings Plans in use
- [ ] No unused or idle resources
- [ ] S3 lifecycle policies configured

## 6. Sustainability
- [ ] Region selected for lowest carbon footprint
- [ ] Resource utilization is reasonable
