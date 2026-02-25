# IAM Permissions for AgentCore Browser

This document describes the required AWS IAM permissions for the AgentCore Browser integration in Zmead AI Agent.

## Overview

The BrowserTool uses AWS Bedrock AgentCore Browser service for real browser automation. This service requires specific IAM permissions to:
- Create and manage browser sessions
- Connect to the browser via CDP (Chrome DevTools Protocol)
- Generate DCV Live View URLs for real-time streaming
- Capture screenshots and interact with web pages

## Required IAM Permissions

### Minimum Required Permissions

The following IAM policy provides the minimum permissions required for AgentCore Browser functionality:

```json
{
    "Version": "2012-10-17",
    "Statement": [
        {
            "Sid": "BedrockAgentCoreBrowserAccess",
            "Effect": "Allow",
            "Action": [
                "bedrock-agentcore:StartBrowserSession",
                "bedrock-agentcore:StopBrowserSession",
                "bedrock-agentcore:GetBrowserSession",
                "bedrock-agentcore:ConnectBrowserAutomationStream",
                "bedrock-agentcore:ConnectBrowserLiveViewStream"
            ],
            "Resource": [
                "arn:aws:bedrock-agentcore:*:aws:browser/*",
                "arn:aws:bedrock-agentcore:*:YOUR_ACCOUNT_ID:browser/*"
            ]
        }
    ]
}
```

> **Important**: The Browser is an AWS-managed service, so the Resource ARN must include `aws` as the account ID (e.g., `arn:aws:bedrock-agentcore:*:aws:browser/*`). This is different from other AgentCore resources that use your own account ID.

### Full Permissions (Recommended for Production)

For full functionality including browser management and listing capabilities:

```json
{
    "Version": "2012-10-17",
    "Statement": [
        {
            "Sid": "BedrockAgentCoreBrowserFullAccess",
            "Effect": "Allow",
            "Action": [
                "bedrock-agentcore:CreateBrowser",
                "bedrock-agentcore:ListBrowsers",
                "bedrock-agentcore:GetBrowser",
                "bedrock-agentcore:DeleteBrowser",
                "bedrock-agentcore:StartBrowserSession",
                "bedrock-agentcore:ListBrowserSessions",
                "bedrock-agentcore:GetBrowserSession",
                "bedrock-agentcore:StopBrowserSession",
                "bedrock-agentcore:UpdateBrowserStream",
                "bedrock-agentcore:ConnectBrowserAutomationStream",
                "bedrock-agentcore:ConnectBrowserLiveViewStream"
            ],
            "Resource": [
                "arn:aws:bedrock-agentcore:*:aws:browser/*",
                "arn:aws:bedrock-agentcore:*:YOUR_ACCOUNT_ID:browser/*"
            ]
        }
    ]
}
```

## Permission Details

| Permission | Purpose | Required |
|------------|---------|----------|
| `StartBrowserSession` | Start a new browser session | Yes |
| `StopBrowserSession` | Stop an active browser session | Yes |
| `GetBrowserSession` | Get session status and details | Yes |
| `ConnectBrowserAutomationStream` | Connect Playwright via CDP WebSocket | Yes |
| `ConnectBrowserLiveViewStream` | Generate DCV Live View presigned URL | Yes |
| `CreateBrowser` | Create browser resources | Recommended |
| `ListBrowsers` | List available browsers | Optional |
| `GetBrowser` | Get browser details | Optional |
| `DeleteBrowser` | Delete browser resources | Optional |
| `ListBrowserSessions` | List active sessions | Optional |
| `UpdateBrowserStream` | Update stream configuration | Optional |

## Resource ARN Format

The resource ARN follows this pattern:
```
arn:aws:bedrock-agentcore:{region}:{account-id}:browser/*
```

For more restrictive access, you can specify:
- Specific region: `arn:aws:bedrock-agentcore:us-west-2:123456789012:browser/*`
- Specific browser: `arn:aws:bedrock-agentcore:us-west-2:123456789012:browser/{browser-id}`

## Setting Up IAM Permissions

### Option 1: IAM User/Role Policy

Attach the policy directly to the IAM user or role running the application:

```bash
aws iam put-user-policy \
    --user-name your-user-name \
    --policy-name AgentCoreBrowserPolicy \
    --policy-document file://agentcore-browser-policy.json
```

### Option 2: IAM Role for EC2/ECS/Lambda

If running on AWS compute services, attach the policy to the execution role:

```bash
aws iam attach-role-policy \
    --role-name your-execution-role \
    --policy-arn arn:aws:iam::aws:policy/your-custom-policy
```

### Option 3: AWS CDK/CloudFormation

```yaml
# CloudFormation snippet
AgentCoreBrowserPolicy:
  Type: AWS::IAM::ManagedPolicy
  Properties:
    PolicyDocument:
      Version: '2012-10-17'
      Statement:
        - Sid: BedrockAgentCoreBrowserAccess
          Effect: Allow
          Action:
            - bedrock-agentcore:StartBrowserSession
            - bedrock-agentcore:StopBrowserSession
            - bedrock-agentcore:GetBrowserSession
            - bedrock-agentcore:ConnectBrowserAutomationStream
            - bedrock-agentcore:ConnectBrowserLiveViewStream
          Resource: !Sub 'arn:aws:bedrock-agentcore:${AWS::Region}:${AWS::AccountId}:browser/*'
```

## Error Messages and Troubleshooting

### Common Permission Errors

#### AccessDeniedException for StartBrowserSession
```
Error: User is not authorized to perform: bedrock-agentcore:StartBrowserSession
```
**Solution**: Add `bedrock-agentcore:StartBrowserSession` permission to your IAM policy.

#### AccessDeniedException for ConnectBrowserAutomationStream
```
Error: User is not authorized to perform: bedrock-agentcore:ConnectBrowserAutomationStream
```
**Solution**: Add `bedrock-agentcore:ConnectBrowserAutomationStream` permission. This is required for Playwright CDP connection.

#### AccessDeniedException for ConnectBrowserLiveViewStream
```
Error: User is not authorized to perform: bedrock-agentcore:ConnectBrowserLiveViewStream
```
**Solution**: Add `bedrock-agentcore:ConnectBrowserLiveViewStream` permission. This is required for DCV Live View URL generation.

### Verifying Permissions

Use AWS CLI to verify your permissions:

```bash
# Check if you can start a browser session
aws bedrock-agentcore start-browser-session --region us-west-2

# Check IAM policy simulation
aws iam simulate-principal-policy \
    --policy-source-arn arn:aws:iam::123456789012:user/your-user \
    --action-names bedrock-agentcore:StartBrowserSession \
    --resource-arns arn:aws:bedrock-agentcore:us-west-2:123456789012:browser/*
```

## Fallback Behavior

When IAM permissions are insufficient or AgentCore Browser is unavailable, the BrowserTool automatically falls back to SimpleBrowser mode:

- **SimpleBrowser**: HTTP-based browser that fetches page content without real browser rendering
- **No Live View**: DCV streaming is not available in fallback mode
- **No Screenshots**: Real screenshots are not captured; content summaries are provided instead

The system logs clear messages indicating which mode is active:
```
INFO: Using SimpleBrowser fallback (no live view available)
```

## Environment Configuration

Control AgentCore Browser usage via environment variable:

```bash
# Enable AgentCore Browser (default)
USE_AGENTCORE_BROWSER=true

# Disable AgentCore Browser (force fallback mode)
USE_AGENTCORE_BROWSER=false
```

## Security Best Practices

1. **Principle of Least Privilege**: Only grant the minimum required permissions
2. **Resource Restrictions**: Limit the resource ARN to specific regions or browser IDs when possible
3. **Condition Keys**: Use IAM condition keys to restrict access based on tags, source IP, etc.
4. **Audit Logging**: Enable CloudTrail logging for AgentCore API calls
5. **Regular Review**: Periodically review and audit IAM permissions

## Nova Web Grounding Permissions

The WebSearchTool uses Amazon Nova 2 Lite Web Grounding for web search. This requires additional IAM permissions:

```json
{
    "Version": "2012-10-17",
    "Statement": [
        {
            "Sid": "BedrockNovaWebGrounding",
            "Effect": "Allow",
            "Action": [
                "bedrock:InvokeModel",
                "bedrock:InvokeTool"
            ],
            "Resource": [
                "arn:aws:bedrock:*:*:inference-profile/us.amazon.nova-2-lite-v1:0",
                "arn:aws:bedrock:*:*:system-tool/amazon.nova_grounding"
            ]
        }
    ]
}
```

### Web Grounding Notes

- **Region**: Web Grounding is only available in US regions (us-east-1, us-west-2)
- **Security**: Data never leaves AWS infrastructure
- **Model**: Uses `us.amazon.nova-2-lite-v1:0` with `nova_grounding` system tool
- **Documentation**: [Nova Web Grounding](https://docs.aws.amazon.com/nova/latest/nova2-userguide/web-grounding.html)

## Related Documentation

- [AWS Bedrock AgentCore Documentation](https://docs.aws.amazon.com/bedrock/latest/userguide/agentcore.html)
- [Nova Web Grounding Documentation](https://docs.aws.amazon.com/nova/latest/nova2-userguide/web-grounding.html)
- [IAM Best Practices](https://docs.aws.amazon.com/IAM/latest/UserGuide/best-practices.html)
- [BrowserTool Implementation](./tools/browser.py)

## S3 Permissions for File Operations

The FileOperationsTool and other tools that create deliverables require S3 permissions. When running in AgentCore Runtime, the execution role must have access to the S3 bucket.

### Required S3 Permissions

```json
{
    "Version": "2012-10-17",
    "Statement": [
        {
            "Sid": "S3DeliverablesBucketAccess",
            "Effect": "Allow",
            "Action": [
                "s3:PutObject",
                "s3:GetObject",
                "s3:DeleteObject",
                "s3:ListBucket"
            ],
            "Resource": [
                "arn:aws:s3:::zmead-deliverables",
                "arn:aws:s3:::zmead-deliverables/*"
            ]
        }
    ]
}
```

### Adding S3 Permissions to AgentCore Execution Role

The AgentCore execution role is specified in `.bedrock_agentcore.yaml`:
```yaml
aws:
  execution_role: arn:aws:iam::YOUR_ACCOUNT_ID:role/AmazonBedrockAgentCoreSDKRuntime-us-west-2-XXXXX
```

Add the S3 policy to this role:

```bash
# Create the policy file
cat > /tmp/s3-policy.json << 'EOF'
{
    "Version": "2012-10-17",
    "Statement": [
        {
            "Sid": "S3DeliverablesBucketAccess",
            "Effect": "Allow",
            "Action": [
                "s3:PutObject",
                "s3:GetObject",
                "s3:DeleteObject",
                "s3:ListBucket"
            ],
            "Resource": [
                "arn:aws:s3:::zmead-deliverables",
                "arn:aws:s3:::zmead-deliverables/*"
            ]
        }
    ]
}
EOF

# Attach inline policy to the execution role
aws iam put-role-policy \
    --role-name AmazonBedrockAgentCoreSDKRuntime-us-west-2-60fc7f8cfe \
    --policy-name S3DeliverablesBucketAccess \
    --policy-document file:///tmp/s3-policy.json
```

### Troubleshooting S3 Permission Errors

#### AuthorizationHeaderMalformed Error
```
Error: AuthorizationHeaderMalformed: The authorization header is malformed; a non-empty Access Key (AKID) must be provided in the credential.
```

**Cause**: The code is trying to use explicit AWS credentials (access key/secret) but they are empty in the AgentCore Runtime environment.

**Solution**: The code has been updated to use the default credential chain when explicit credentials are not provided. This allows boto3 to automatically use the IAM role credentials in AgentCore Runtime.

#### AccessDenied Error
```
Error: AccessDenied: Access Denied
```

**Cause**: The AgentCore execution role doesn't have permission to access the S3 bucket.

**Solution**: Add the S3 policy to the execution role as shown above.
