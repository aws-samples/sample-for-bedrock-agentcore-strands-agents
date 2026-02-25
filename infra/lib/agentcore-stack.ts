import * as cdk from 'aws-cdk-lib';
import * as iam from 'aws-cdk-lib/aws-iam';
import * as ecr from 'aws-cdk-lib/aws-ecr';
import * as logs from 'aws-cdk-lib/aws-logs';
import { Construct } from 'constructs';
import { NagSuppressions } from 'cdk-nag';

export interface AgentCoreStackProps extends cdk.StackProps {
  /** S3 bucket name for deliverables (from ZmeadStack) */
  deliverablesBucketName: string;
  /** Agent name (alphanumeric and underscores only) */
  agentName?: string;
}

export class AgentCoreStack extends cdk.Stack {
  public readonly agentRuntimeArn: string;
  public readonly agentRuntimeId: string;

  constructor(scope: Construct, id: string, props: AgentCoreStackProps) {
    super(scope, id, props);

    const agentName = props.agentName || 'zmead_agent';
    const deliverablesBucketArn = `arn:aws:s3:::${props.deliverablesBucketName}`;

    // ========== ECR Repository ==========
    const ecrRepo = new ecr.Repository(this, 'AgentEcrRepo', {
      repositoryName: `zmead-agent`,
      removalPolicy: cdk.RemovalPolicy.DESTROY,
      emptyOnDelete: true,
      imageScanOnPush: true,
    });

    // ========== IAM Role for AgentCore Runtime ==========
    const agentExecutionRole = new iam.Role(this, 'AgentExecutionRole', {
      roleName: `ZmeadAgentCoreExecutionRole`,
      assumedBy: new iam.ServicePrincipal('bedrock-agentcore.amazonaws.com', {
        conditions: {
          StringEquals: { 'aws:SourceAccount': this.account },
          ArnLike: { 'aws:SourceArn': `arn:aws:bedrock-agentcore:${this.region}:${this.account}:*` },
        },
      }),
      managedPolicies: [
        iam.ManagedPolicy.fromAwsManagedPolicyName('BedrockAgentCoreFullAccess'),
      ],
    });

    // ECR access
    agentExecutionRole.addToPolicy(new iam.PolicyStatement({
      sid: 'ECRImageAccess',
      actions: [
        'ecr:BatchGetImage',
        'ecr:GetDownloadUrlForLayer',
        'ecr:BatchCheckLayerAvailability',
      ],
      resources: [ecrRepo.repositoryArn],
    }));

    agentExecutionRole.addToPolicy(new iam.PolicyStatement({
      sid: 'ECRTokenAccess',
      actions: ['ecr:GetAuthorizationToken'],
      resources: ['*'],
    }));

    // CloudWatch Logs
    agentExecutionRole.addToPolicy(new iam.PolicyStatement({
      sid: 'CloudWatchLogs',
      actions: [
        'logs:DescribeLogStreams',
        'logs:CreateLogGroup',
        'logs:DescribeLogGroups',
        'logs:CreateLogStream',
        'logs:PutLogEvents',
      ],
      resources: ['*'],
    }));

    // X-Ray Tracing
    agentExecutionRole.addToPolicy(new iam.PolicyStatement({
      sid: 'XRayTracing',
      actions: [
        'xray:PutTraceSegments',
        'xray:PutTelemetryRecords',
        'xray:GetSamplingRules',
        'xray:GetSamplingTargets',
      ],
      resources: ['*'],
    }));

    // CloudWatch Metrics
    agentExecutionRole.addToPolicy(new iam.PolicyStatement({
      sid: 'CloudWatchMetrics',
      actions: ['cloudwatch:PutMetricData'],
      resources: ['*'],
      conditions: {
        StringEquals: { 'cloudwatch:namespace': 'bedrock-agentcore' },
      },
    }));

    // Workload Identity
    agentExecutionRole.addToPolicy(new iam.PolicyStatement({
      sid: 'GetAgentAccessToken',
      actions: [
        'bedrock-agentcore:GetWorkloadAccessToken',
        'bedrock-agentcore:GetWorkloadAccessTokenForJWT',
        'bedrock-agentcore:GetWorkloadAccessTokenForUserId',
      ],
      resources: [
        `arn:aws:bedrock-agentcore:${this.region}:${this.account}:workload-identity-directory/default`,
        `arn:aws:bedrock-agentcore:${this.region}:${this.account}:workload-identity-directory/default/workload-identity/*`,
      ],
    }));

    // Bedrock Model Invocation
    agentExecutionRole.addToPolicy(new iam.PolicyStatement({
      sid: 'BedrockModelInvocation',
      actions: [
        'bedrock:InvokeModel',
        'bedrock:InvokeModelWithResponseStream',
      ],
      resources: ['*'],
    }));

    // S3 Deliverables Access
    agentExecutionRole.addToPolicy(new iam.PolicyStatement({
      sid: 'S3DeliverablesBucketAccess',
      actions: [
        's3:PutObject',
        's3:GetObject',
        's3:DeleteObject',
        's3:ListBucket',
      ],
      resources: [
        deliverablesBucketArn,
        `${deliverablesBucketArn}/*`,
      ],
    }));

    // AgentCore Browser - AWS-managed service uses 'aws' as account ID
    agentExecutionRole.addToPolicy(new iam.PolicyStatement({
      sid: 'AgentCoreBrowserAccess',
      actions: [
        'bedrock-agentcore:StartBrowserSession',
        'bedrock-agentcore:StopBrowserSession',
        'bedrock-agentcore:GetBrowserSession',
        'bedrock-agentcore:ConnectBrowserAutomationStream',
        'bedrock-agentcore:ConnectBrowserLiveViewStream',
        'bedrock-agentcore:GetBrowser',
      ],
      resources: [
        'arn:aws:bedrock-agentcore:*:aws:browser/*',  // AWS-managed browser
        `arn:aws:bedrock-agentcore:${this.region}:${this.account}:browser/*`,  // Custom browser if any
      ],
    }));

    // AgentCore Code Interpreter - AWS-managed service
    agentExecutionRole.addToPolicy(new iam.PolicyStatement({
      sid: 'AgentCoreCodeInterpreterAccess',
      actions: [
        'bedrock-agentcore:StartCodeInterpreterSession',
        'bedrock-agentcore:InvokeCodeInterpreter',
        'bedrock-agentcore:GetCodeInterpreter',
      ],
      resources: [
        'arn:aws:bedrock-agentcore:*:aws:code-interpreter/*',
        `arn:aws:bedrock-agentcore:${this.region}:${this.account}:code-interpreter/*`,
      ],
    }));

    // AgentCore Memory
    agentExecutionRole.addToPolicy(new iam.PolicyStatement({
      sid: 'AgentCoreMemoryAccess',
      actions: [
        'bedrock-agentcore:CreateEvent',
        'bedrock-agentcore:ListEvents',
        'bedrock-agentcore:GetMemory',
        'bedrock-agentcore:RetrieveMemory',
      ],
      resources: [`arn:aws:bedrock-agentcore:${this.region}:${this.account}:memory/*`],
    }));

    // Web Search
    agentExecutionRole.addToPolicy(new iam.PolicyStatement({
      sid: 'AgentCoreWebSearchAccess',
      actions: ['bedrock-agentcore:SearchWeb'],
      resources: ['*'],
    }));

    // ========== AgentCore Runtime (L1 CfnResource) ==========
    const agentRuntime = new cdk.CfnResource(this, 'AgentRuntime', {
      type: 'AWS::BedrockAgentCore::Runtime',
      properties: {
        AgentRuntimeName: agentName,
        AgentRuntimeArtifact: {
          ContainerConfiguration: {
            ContainerUri: `${ecrRepo.repositoryUri}:latest`,
          },
        },
        RoleArn: agentExecutionRole.roleArn,
        NetworkConfiguration: {
          NetworkMode: 'PUBLIC',
        },
        Description: 'Zmead AI Agent Runtime',
        EnvironmentVariables: {
          S3_BUCKET_NAME: props.deliverablesBucketName,
          AWS_REGION: this.region,
          S3_REGION: this.region,
          BEDROCK_REGION: this.region,
          // Use AWS-managed tools
          BROWSER_ID: 'aws.browser.v1',
          CODE_INTERPRETER_ID: 'aws.codeinterpreter.v1',
        },
      },
    });

    // Ensure role is created before runtime
    agentRuntime.addDependency(agentExecutionRole.node.defaultChild as cdk.CfnResource);

    // Extract runtime ID and ARN
    this.agentRuntimeId = agentRuntime.getAtt('AgentRuntimeId').toString();
    this.agentRuntimeArn = agentRuntime.getAtt('AgentRuntimeArn').toString();

    // ========== CloudWatch Log Group for AgentCore ==========
    const logGroup = new logs.LogGroup(this, 'AgentCoreLogGroup', {
      logGroupName: `/aws/vendedlogs/bedrock-agentcore/${agentName}`,
      retention: logs.RetentionDays.TWO_WEEKS,
      removalPolicy: cdk.RemovalPolicy.DESTROY,
    });

    // ========== cdk-nag Suppressions ==========
    // IAM4: BedrockAgentCoreFullAccess is required for AgentCore Runtime
    NagSuppressions.addResourceSuppressions(agentExecutionRole, [{
      id: 'AwsSolutions-IAM4',
      reason: 'BedrockAgentCoreFullAccess managed policy is required for AgentCore Runtime execution. No customer-managed equivalent exists.',
      appliesTo: ['Policy::arn:<AWS::Partition>:iam::aws:policy/BedrockAgentCoreFullAccess'],
    }]);

    // IAM5: Wildcards required for AgentCore services (browser, code-interpreter, memory are dynamic resources)
    NagSuppressions.addResourceSuppressions(agentExecutionRole, [{
      id: 'AwsSolutions-IAM5',
      reason: 'AgentCore services (Browser, Code Interpreter, Memory) create dynamic session resources requiring wildcard. ECR auth and CloudWatch Logs require resource:*.',
      appliesTo: [{ regex: '/^Resource::.*\\*$/g' }],
    }], true);

    // ========== Outputs ==========
    new cdk.CfnOutput(this, 'AgentRuntimeId', {
      value: this.agentRuntimeId,
      description: 'AgentCore Runtime ID',
      exportName: 'ZmeadAgentRuntimeId',
    });

    new cdk.CfnOutput(this, 'AgentRuntimeArn', {
      value: this.agentRuntimeArn,
      description: 'AgentCore Runtime ARN',
      exportName: 'ZmeadAgentRuntimeArn',
    });

    new cdk.CfnOutput(this, 'EcrRepositoryUri', {
      value: ecrRepo.repositoryUri,
      description: 'ECR repository URI for agent container',
      exportName: 'ZmeadAgentEcrUri',
    });

    new cdk.CfnOutput(this, 'AgentExecutionRoleArn', {
      value: agentExecutionRole.roleArn,
      description: 'IAM role ARN for AgentCore Runtime',
      exportName: 'ZmeadAgentExecutionRoleArn',
    });
  }
}
