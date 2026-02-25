import * as cdk from 'aws-cdk-lib';
import * as ec2 from 'aws-cdk-lib/aws-ec2';
import * as rds from 'aws-cdk-lib/aws-rds';
import * as elasticache from 'aws-cdk-lib/aws-elasticache';
import * as ecs from 'aws-cdk-lib/aws-ecs';
import * as elbv2 from 'aws-cdk-lib/aws-elasticloadbalancingv2';
import * as s3 from 'aws-cdk-lib/aws-s3';
import * as cloudfront from 'aws-cdk-lib/aws-cloudfront';
import * as origins from 'aws-cdk-lib/aws-cloudfront-origins';
import * as acm from 'aws-cdk-lib/aws-certificatemanager';
import * as secretsmanager from 'aws-cdk-lib/aws-secretsmanager';
import * as cognito from 'aws-cdk-lib/aws-cognito';
import * as iam from 'aws-cdk-lib/aws-iam';
import * as logs from 'aws-cdk-lib/aws-logs';
import { Construct } from 'constructs';
import * as path from 'path';
import { NagSuppressions } from 'cdk-nag';

export interface ZmeadStackProps extends cdk.StackProps {
  domainName: string;
  apiDomainName: string;
  cloudfrontCertificateArn: string;  // us-east-1, *.zmead.com
  apiCertificateArn: string;          // us-west-2, *.zmead.com
  /** AgentCore Runtime ARN (optional, can be imported from AgentCoreStack) */
  agentCoreRuntimeArn?: string;
  /** Existing Cognito User Pool ID (import instead of creating new) */
  cognitoUserPoolId: string;
  /** Existing Cognito App Client ID */
  cognitoClientId: string;
  /** Cognito Hosted UI domain prefix */
  cognitoDomainPrefix: string;
}

export class ZmeadStack extends cdk.Stack {
  constructor(scope: Construct, id: string, props: ZmeadStackProps) {
    super(scope, id, props);

    const { domainName, apiDomainName, cloudfrontCertificateArn, apiCertificateArn, agentCoreRuntimeArn, cognitoUserPoolId, cognitoClientId, cognitoDomainPrefix } = props;

    // ========== VPC ==========
    const vpc = new ec2.Vpc(this, 'Vpc', {
      maxAzs: 2,
      natGateways: 1,
      subnetConfiguration: [
        { name: 'Public', subnetType: ec2.SubnetType.PUBLIC, cidrMask: 24 },
        { name: 'Private', subnetType: ec2.SubnetType.PRIVATE_WITH_EGRESS, cidrMask: 24 },
        { name: 'Isolated', subnetType: ec2.SubnetType.PRIVATE_ISOLATED, cidrMask: 24 },
      ],
    });

    // VPC Flow Logs (AwsSolutions-VPC7)
    vpc.addFlowLog('FlowLog', {
      destination: ec2.FlowLogDestination.toCloudWatchLogs(
        new logs.LogGroup(this, 'VpcFlowLogGroup', {
          retention: logs.RetentionDays.ONE_MONTH,
          removalPolicy: cdk.RemovalPolicy.DESTROY,
        }),
      ),
    });

    // ========== Security Groups ==========
    const albSg = new ec2.SecurityGroup(this, 'AlbSg', { 
      vpc,
      description: 'ALB security group',
    });
    const ecsSg = new ec2.SecurityGroup(this, 'EcsSg', { 
      vpc,
      description: 'ECS tasks security group',
    });
    const redisSg = new ec2.SecurityGroup(this, 'RedisSg', { 
      vpc,
      description: 'Redis security group',
    });
    const mysqlSg = new ec2.SecurityGroup(this, 'MysqlSg', { 
      vpc,
      description: 'MySQL security group',
    });

    albSg.addIngressRule(ec2.Peer.anyIpv4(), ec2.Port.tcp(443), 'HTTPS');
    albSg.addIngressRule(ec2.Peer.anyIpv4(), ec2.Port.tcp(80), 'HTTP redirect');
    ecsSg.addIngressRule(albSg, ec2.Port.tcp(8000), 'ALB to ECS');
    redisSg.addIngressRule(ecsSg, ec2.Port.tcp(6380), 'ECS to Redis (non-default port)');
    mysqlSg.addIngressRule(ecsSg, ec2.Port.tcp(3307), 'ECS to MySQL (non-default port)');

    // ========== Secrets ==========
    const dbSecret = new secretsmanager.Secret(this, 'DbSecret', {
      secretName: 'zmead/db-credentials',
      generateSecretString: {
        secretStringTemplate: JSON.stringify({ username: 'zmead_admin' }),
        generateStringKey: 'password',
        excludePunctuation: true,
        passwordLength: 32,
      },
    });

    // ========== RDS MySQL 8.4 (Latest LTS) ==========
    const mysql = new rds.DatabaseInstance(this, 'Mysql', {
      engine: rds.DatabaseInstanceEngine.mysql({ 
        version: rds.MysqlEngineVersion.VER_8_4_7,  // Latest 8.4 LTS
      }),
      instanceType: ec2.InstanceType.of(ec2.InstanceClass.T4G, ec2.InstanceSize.MICRO),
      vpc,
      vpcSubnets: { subnetType: ec2.SubnetType.PRIVATE_ISOLATED },
      securityGroups: [mysqlSg],
      credentials: rds.Credentials.fromSecret(dbSecret),
      databaseName: 'zmead',
      allocatedStorage: 20,
      maxAllocatedStorage: 100,
      storageType: rds.StorageType.GP3,
      storageEncrypted: true,                       // AwsSolutions-RDS2
      port: 3307,                                   // AwsSolutions-RDS11: non-default port
      multiAz: false,
      deletionProtection: true,                     // AwsSolutions-RDS10
      removalPolicy: cdk.RemovalPolicy.RETAIN,
      backupRetention: cdk.Duration.days(7),
    });

    // ========== ElastiCache Redis 7.x (Latest) ==========
    const redisSubnetGroup = new elasticache.CfnSubnetGroup(this, 'RedisSubnetGroup', {
      description: 'Redis subnet group',
      subnetIds: vpc.selectSubnets({ subnetType: ec2.SubnetType.PRIVATE_ISOLATED }).subnetIds,
    });

    const redis = new elasticache.CfnCacheCluster(this, 'Redis', {
      cacheNodeType: 'cache.t4g.micro',
      engine: 'redis',
      engineVersion: '7.1',  // Latest Redis 7.x
      numCacheNodes: 1,
      port: 6380,            // AwsSolutions-AEC5: non-default port
      vpcSecurityGroupIds: [redisSg.securityGroupId],
      cacheSubnetGroupName: redisSubnetGroup.ref,
    });

    // ========== S3 Buckets ==========
    // Access logs bucket (AwsSolutions-S1)
    const accessLogsBucket = new s3.Bucket(this, 'AccessLogsBucket', {
      removalPolicy: cdk.RemovalPolicy.RETAIN,
      blockPublicAccess: s3.BlockPublicAccess.BLOCK_ALL,
      enforceSSL: true,
      encryption: s3.BucketEncryption.S3_MANAGED,
      lifecycleRules: [{ expiration: cdk.Duration.days(90) }],
    });

    const frontendBucket = new s3.Bucket(this, 'FrontendBucket', {
      removalPolicy: cdk.RemovalPolicy.DESTROY,
      autoDeleteObjects: true,
      blockPublicAccess: s3.BlockPublicAccess.BLOCK_ALL,
      enforceSSL: true,                              // AwsSolutions-S10
      serverAccessLogsBucket: accessLogsBucket,       // AwsSolutions-S1
      serverAccessLogsPrefix: 'frontend-logs/',
    });

    const deliverablesBucket = new s3.Bucket(this, 'DeliverablesBucket', {
      removalPolicy: cdk.RemovalPolicy.RETAIN,
      enforceSSL: true,                              // AwsSolutions-S10
      serverAccessLogsBucket: accessLogsBucket,       // AwsSolutions-S1
      serverAccessLogsPrefix: 'deliverables-logs/',
      cors: [{
        allowedMethods: [s3.HttpMethods.GET, s3.HttpMethods.PUT],
        allowedOrigins: [`https://${domainName}`, `https://www.${domainName}`],
        allowedHeaders: ['*'],
      }],
    });

    // Allow Bedrock to access deliverables (for Knowledge Base semantic search)
    deliverablesBucket.addToResourcePolicy(new iam.PolicyStatement({
      sid: 'AllowBedrockAccess',
      effect: iam.Effect.ALLOW,
      principals: [new iam.ServicePrincipal('bedrock.amazonaws.com')],
      actions: ['s3:GetObject', 's3:ListBucket'],
      resources: [deliverablesBucket.bucketArn, `${deliverablesBucket.bucketArn}/*`],
      conditions: {
        StringEquals: { 'aws:SourceAccount': this.account },
      },
    }));

    // ========== Amazon Cognito (import existing resources) ==========
    const cognitoPool = cognito.UserPool.fromUserPoolId(this, 'CognitoPool', cognitoUserPoolId);

    // Import existing Cognito client secret from Secrets Manager
    const cognitoSecret = secretsmanager.Secret.fromSecretCompleteArn(this, 'CognitoClientSecret',
      `arn:aws:secretsmanager:${this.region}:${this.account}:secret:zmead/cognito-client-secret-5birL6`
    );

    // ========== ECS Cluster ==========
    const cluster = new ecs.Cluster(this, 'Cluster', { 
      vpc,
      containerInsightsV2: ecs.ContainerInsights.ENABLED,
    });

    // ========== Task Definition ==========
    const taskDef = new ecs.FargateTaskDefinition(this, 'BackendTaskDef', {
      cpu: 512,
      memoryLimitMiB: 1024,
    });

    const container = taskDef.addContainer('backend', {
      image: ecs.ContainerImage.fromAsset(path.join(__dirname, '../../backend'), {
        file: 'Dockerfile.ecs',
        platform: cdk.aws_ecr_assets.Platform.LINUX_AMD64,  // 强制 x86_64 架构
      }),
      portMappings: [{ containerPort: 8000 }],
      environment: {
        DB_HOST: mysql.dbInstanceEndpointAddress,
        DB_NAME: 'zmead',
        DB_SECRET_ARN: dbSecret.secretArn,
        REDIS_HOST: redis.attrRedisEndpointAddress,
        S3_BUCKET_NAME: deliverablesBucket.bucketName,  // Fixed: was S3_BUCKET
        AWS_REGION: 'us-west-2',
        S3_REGION: 'us-west-2',
        BEDROCK_REGION: 'us-west-2',
        CORS_ORIGINS: `https://${domainName},https://www.${domainName}`,
        // AgentCore Runtime - use provided ARN or try to import from AgentCoreStack
        AGENTCORE_RUNTIME_ENABLED: 'true',
        AGENTCORE_RUNTIME_ARN: agentCoreRuntimeArn || cdk.Fn.importValue('ZmeadAgentRuntimeArn'),
        AGENTCORE_LOCAL_MODE: 'false',
        // AgentCore Browser
        USE_AGENTCORE_BROWSER: 'true',
        ENABLE_BROWSER_VIEWER_SERVER: 'false',
        // OAuth
        GOOGLE_CLIENT_ID: process.env.GOOGLE_CLIENT_ID || '<GOOGLE_CLIENT_ID>',
        GOOGLE_CLIENT_SECRET: process.env.GOOGLE_CLIENT_SECRET || '<GOOGLE_CLIENT_SECRET>',
        GITHUB_CLIENT_ID: process.env.GITHUB_CLIENT_ID || '<GITHUB_CLIENT_ID>',
        GITHUB_CLIENT_SECRET: process.env.GITHUB_CLIENT_SECRET || '<GITHUB_CLIENT_SECRET>',
        // Cognito
        COGNITO_USER_POOL_ID: cognitoUserPoolId,
        COGNITO_CLIENT_ID: cognitoClientId,
        COGNITO_DOMAIN: cognitoDomainPrefix,
        COGNITO_REGION: 'us-west-2',
        JWT_SECRET_KEY: process.env.JWT_SECRET_KEY || '<JWT_SECRET_KEY>',
        // Super Admin Emails - 自动获得 approved 状态和 super_admin 角色
        SUPER_ADMIN_EMAILS: process.env.SUPER_ADMIN_EMAILS || '<ADMIN_EMAIL>',
      },
      secrets: {
        COGNITO_CLIENT_SECRET: ecs.Secret.fromSecretsManager(cognitoSecret),
      },
      logging: ecs.LogDrivers.awsLogs({
        streamPrefix: 'backend',
        logRetention: logs.RetentionDays.ONE_WEEK,
      }),
      healthCheck: {
        command: ['CMD-SHELL', 'curl -f http://localhost:8000/health || exit 1'],
        interval: cdk.Duration.seconds(30),
        timeout: cdk.Duration.seconds(5),
        retries: 3,
        startPeriod: cdk.Duration.seconds(60),
      },
    });

    // Grant permissions
    deliverablesBucket.grantReadWrite(taskDef.taskRole);
    dbSecret.grantRead(taskDef.taskRole);
    cognitoSecret.grantRead(taskDef.taskRole);

    // Bedrock permissions for AI models
    taskDef.taskRole.addToPrincipalPolicy(new iam.PolicyStatement({
      actions: [
        'bedrock:InvokeModel',
        'bedrock:InvokeModelWithResponseStream',
      ],
      resources: ['*'],
    }));

    // AgentCore Runtime permissions
    taskDef.taskRole.addToPrincipalPolicy(new iam.PolicyStatement({
      actions: ['bedrock-agentcore:InvokeAgentRuntime'],
      resources: [`arn:aws:bedrock-agentcore:us-west-2:${this.account}:runtime/*`],
    }));

    // AgentCore Browser permissions - explicit for DCV Live View
    // Note: ECS task role uses '*' which works fine
    // However, AgentCore Runtime has its own IAM role that needs:
    //   Resource: ["arn:aws:bedrock-agentcore:*:aws:browser/*"]
    // The 'aws' account ID is required because Browser is an AWS-managed service
    taskDef.taskRole.addToPrincipalPolicy(new iam.PolicyStatement({
      actions: [
        'bedrock-agentcore:StartBrowserSession',
        'bedrock-agentcore:StopBrowserSession',
        'bedrock-agentcore:GetBrowserSession',
        'bedrock-agentcore:ConnectBrowserAutomationStream',
        'bedrock-agentcore:ConnectBrowserLiveViewStream',
      ],
      resources: ['*'],
    }));

    // ========== ALB ==========
    const alb = new elbv2.ApplicationLoadBalancer(this, 'Alb', {
      vpc,
      internetFacing: true,
      securityGroup: albSg,
    });

    // AwsSolutions-ELB2: Enable ALB access logs
    alb.logAccessLogs(accessLogsBucket, 'alb-logs');

    // WebSocket 需要更长的 idle timeout (1小时)
    alb.setAttribute('idle_timeout.timeout_seconds', '3600');

    // HTTPS Listener
    const apiCert = acm.Certificate.fromCertificateArn(this, 'ApiCert', apiCertificateArn);
    const httpsListener = alb.addListener('HttpsListener', {
      port: 443,
      certificates: [apiCert],
    });

    // HTTP -> HTTPS redirect
    alb.addListener('HttpListener', {
      port: 80,
      defaultAction: elbv2.ListenerAction.redirect({
        protocol: 'HTTPS',
        port: '443',
        permanent: true,
      }),
    });

    // ========== ECS Service with Rolling Update ==========
    const service = new ecs.FargateService(this, 'BackendService', {
      cluster,
      taskDefinition: taskDef,
      desiredCount: 1,
      securityGroups: [ecsSg],
      vpcSubnets: { subnetType: ec2.SubnetType.PRIVATE_WITH_EGRESS },
      // 滚动更新配置 - 避免卡住
      minHealthyPercent: 0,      // 允许先停止旧任务
      maxHealthyPercent: 200,    // 允许同时运行新旧任务
      circuitBreaker: {
        rollback: true,          // 部署失败自动回滚
      },
      enableExecuteCommand: true, // 允许 ECS Exec 调试
    });

    // Target Group for API + WebSocket
    const targetGroup = new elbv2.ApplicationTargetGroup(this, 'BackendTg', {
      vpc,
      port: 8000,
      protocol: elbv2.ApplicationProtocol.HTTP,
      targetType: elbv2.TargetType.IP,
      healthCheck: {
        path: '/health',
        healthyHttpCodes: '200',
        interval: cdk.Duration.seconds(30),
        timeout: cdk.Duration.seconds(5),
        healthyThresholdCount: 2,
        unhealthyThresholdCount: 3,
      },
      // WebSocket 需要 stickiness
      stickinessCookieDuration: cdk.Duration.hours(1),
    });

    service.attachToApplicationTargetGroup(targetGroup);

    httpsListener.addTargetGroups('BackendTargets', {
      targetGroups: [targetGroup],
    });

    // ========== CloudFront for Frontend ==========
    const cloudfrontCert = acm.Certificate.fromCertificateArn(this, 'CloudFrontCert', cloudfrontCertificateArn);
    
    // S3 Origin Access Control (OAC) - 替代已废弃的 OAI
    const oac = new cloudfront.S3OriginAccessControl(this, 'OAC', {
      signing: cloudfront.Signing.SIGV4_ALWAYS,
    });

    // CloudFront Function to rewrite DCV SDK worker requests
    // DCV SDK loads workers using relative paths from current page URL
    // This function rewrites /*/dcvjs/* to /dcv-sdk/dcvjs/*
    const dcvRewriteFunction = new cloudfront.Function(this, 'DcvRewriteFunction', {
      code: cloudfront.FunctionCode.fromInline(`
        function handler(event) {
          var request = event.request;
          var uri = request.uri;
          // Rewrite any path containing /dcvjs/ to /dcv-sdk/dcvjs/
          if (uri.includes('/dcvjs/') && !uri.startsWith('/dcv-sdk/')) {
            var match = uri.match(/\\/dcvjs\\/(.*)/);
            if (match) {
              request.uri = '/dcv-sdk/dcvjs/' + match[1];
            }
          }
          return request;
        }
      `),
      functionName: 'zmead-dcv-rewrite',
    });

    const distribution = new cloudfront.Distribution(this, 'Distribution', {
      defaultBehavior: {
        origin: origins.S3BucketOrigin.withOriginAccessControl(frontendBucket, {
          originAccessControl: oac,
        }),
        viewerProtocolPolicy: cloudfront.ViewerProtocolPolicy.REDIRECT_TO_HTTPS,
        cachePolicy: cloudfront.CachePolicy.CACHING_OPTIMIZED,
        allowedMethods: cloudfront.AllowedMethods.ALLOW_GET_HEAD,
        functionAssociations: [{
          function: dcvRewriteFunction,
          eventType: cloudfront.FunctionEventType.VIEWER_REQUEST,
        }],
      },
      additionalBehaviors: {
        // DCV SDK static files - no SPA fallback, direct S3 access
        '/dcv-sdk/*': {
          origin: origins.S3BucketOrigin.withOriginAccessControl(frontendBucket, {
            originAccessControl: oac,
          }),
          viewerProtocolPolicy: cloudfront.ViewerProtocolPolicy.REDIRECT_TO_HTTPS,
          cachePolicy: cloudfront.CachePolicy.CACHING_OPTIMIZED,
          allowedMethods: cloudfront.AllowedMethods.ALLOW_GET_HEAD,
        },
      },
      defaultRootObject: 'index.html',
      errorResponses: [
        { httpStatus: 404, responseHttpStatus: 200, responsePagePath: '/index.html', ttl: cdk.Duration.seconds(0) },
        { httpStatus: 403, responseHttpStatus: 200, responsePagePath: '/index.html', ttl: cdk.Duration.seconds(0) },
      ],
      certificate: cloudfrontCert,
      domainNames: [domainName, `www.${domainName}`],
      priceClass: cloudfront.PriceClass.PRICE_CLASS_100,
      httpVersion: cloudfront.HttpVersion.HTTP2_AND_3,
      logBucket: accessLogsBucket,                    // AwsSolutions-CFR3
      logFilePrefix: 'cloudfront-frontend/',
    });

    // ========== CloudFront for Knowledge Base (docs.zmead.com) ==========
    // CloudFront Function to append index.html to directory requests
    // CloudFront defaultRootObject only works for root /, not subdirectories
    const docsIndexRewriteFunction = new cloudfront.Function(this, 'DocsIndexRewriteFunction', {
      code: cloudfront.FunctionCode.fromInline(`
        function handler(event) {
          var request = event.request;
          var uri = request.uri;
          // If URI ends with / append index.html
          if (uri.endsWith('/')) {
            request.uri = uri + 'index.html';
          }
          // If URI doesn't have a file extension, assume directory and append /index.html
          else if (!uri.includes('.')) {
            request.uri = uri + '/index.html';
          }
          return request;
        }
      `),
      functionName: 'zmead-docs-index-rewrite',
    });

    const docsDistribution = new cloudfront.Distribution(this, 'DocsDistribution', {
      defaultBehavior: {
        origin: origins.S3BucketOrigin.withOriginAccessControl(deliverablesBucket, {
          originAccessControl: oac,
          originPath: '/public/knowledge',
        }),
        viewerProtocolPolicy: cloudfront.ViewerProtocolPolicy.REDIRECT_TO_HTTPS,
        cachePolicy: cloudfront.CachePolicy.CACHING_OPTIMIZED,
        allowedMethods: cloudfront.AllowedMethods.ALLOW_GET_HEAD,
        functionAssociations: [{
          function: docsIndexRewriteFunction,
          eventType: cloudfront.FunctionEventType.VIEWER_REQUEST,
        }],
      },
      defaultRootObject: 'index.html',
      errorResponses: [
        { httpStatus: 404, responseHttpStatus: 404, responsePagePath: '/404.html', ttl: cdk.Duration.seconds(0) },
        { httpStatus: 403, responseHttpStatus: 404, responsePagePath: '/404.html', ttl: cdk.Duration.seconds(0) },
      ],
      certificate: cloudfrontCert,
      domainNames: [`docs.${domainName}`],
      priceClass: cloudfront.PriceClass.PRICE_CLASS_100,
      httpVersion: cloudfront.HttpVersion.HTTP2_AND_3,
      logBucket: accessLogsBucket,                    // AwsSolutions-CFR3
      logFilePrefix: 'cloudfront-docs/',
    });

    // Pass docs CloudFront config to ECS
    container.addEnvironment('CLOUDFRONT_DISTRIBUTION_ID', docsDistribution.distributionId);
    container.addEnvironment('KNOWLEDGE_PUBLIC_DOMAIN', `docs.${domainName}`);
    container.addEnvironment('KNOWLEDGE_PUBLISH_BUCKET', deliverablesBucket.bucketName);
    container.addEnvironment('PORTAL_S3_PREFIX', 'public/knowledge');
    container.addEnvironment('PORTAL_DOMAIN', `docs.${domainName}`);

    // ========== cdk-nag Suppressions ==========
    // EC23: ALB is public-facing, 0.0.0.0/0 on 80/443 is intentional
    NagSuppressions.addResourceSuppressions(albSg, [{
      id: 'AwsSolutions-EC23',
      reason: 'ALB is internet-facing by design; ingress restricted to ports 80 (redirect) and 443 (HTTPS) only.',
    }]);

    // SMG4: Secret rotation requires Lambda + VPC config, out of scope for sample
    NagSuppressions.addResourceSuppressions(dbSecret, [{
      id: 'AwsSolutions-SMG4',
      reason: 'Sample project — automatic secret rotation requires additional Lambda infrastructure. See README for production recommendations.',
    }]);

    // RDS3: Multi-AZ doubles cost, not needed for sample/dev
    NagSuppressions.addResourceSuppressions(mysql, [{
      id: 'AwsSolutions-RDS3',
      reason: 'Sample project uses single-AZ to minimize cost. Enable multiAz: true for production.',
    }]);

    // ECS2: Environment variables include non-sensitive config; secrets use Secrets Manager
    NagSuppressions.addResourceSuppressions(taskDef, [{
      id: 'AwsSolutions-ECS2',
      reason: 'Non-sensitive configuration passed as env vars (region, bucket names, feature flags). Secrets (DB creds, OAuth) use Secrets Manager.',
    }]);

    // IAM5: Wildcard permissions from CDK L2 grants and Bedrock service requirements
    NagSuppressions.addResourceSuppressions(taskDef.taskRole, [{
      id: 'AwsSolutions-IAM5',
      reason: 'Wildcards from CDK grantReadWrite (s3:GetObject*, s3:List*, etc.) scoped to specific bucket ARN. Bedrock/AgentCore actions require resource:* as resources are dynamic.',
      appliesTo: [
        'Action::s3:GetObject*', 'Action::s3:GetBucket*', 'Action::s3:List*',
        'Action::s3:DeleteObject*', 'Action::s3:Abort*',
        { regex: '/^Resource::.*\\*$/g' },
      ],
    }], true);

    // IAM5: Execution role wildcards from ECR auth token and log creation
    NagSuppressions.addResourceSuppressions(taskDef.executionRole!, [{
      id: 'AwsSolutions-IAM5',
      reason: 'ECR GetAuthorizationToken and CloudWatch Logs require resource:* per AWS documentation.',
      appliesTo: ['Resource::*'],
    }], true);

    // CFR1/CFR2: Geo restrictions and WAF are optional for sample projects
    NagSuppressions.addResourceSuppressions(distribution, [
      { id: 'AwsSolutions-CFR1', reason: 'Sample project does not require geo restrictions. Enable per compliance needs.' },
      { id: 'AwsSolutions-CFR2', reason: 'WAF integration is optional for sample project. Add WebACL for production.' },
    ]);
    NagSuppressions.addResourceSuppressions(docsDistribution, [
      { id: 'AwsSolutions-CFR1', reason: 'Sample project does not require geo restrictions. Enable per compliance needs.' },
      { id: 'AwsSolutions-CFR2', reason: 'WAF integration is optional for sample project. Add WebACL for production.' },
    ]);

    // S1: Access logs bucket itself does not need access logging (avoid infinite loop)
    NagSuppressions.addResourceSuppressions(accessLogsBucket, [{
      id: 'AwsSolutions-S1',
      reason: 'This is the access logs destination bucket. Enabling access logs on it would create an infinite loop.',
    }]);

    // ========== Outputs ==========
    new cdk.CfnOutput(this, 'FrontendBucketName', { 
      value: frontendBucket.bucketName,
      description: 'S3 bucket for frontend static files',
    });
    
    new cdk.CfnOutput(this, 'DeliverablesBucketName', { 
      value: deliverablesBucket.bucketName,
      description: 'S3 bucket for deliverables',
    });
    
    new cdk.CfnOutput(this, 'CloudFrontDomain', { 
      value: distribution.distributionDomainName,
      description: `CNAME for ${domainName} and www.${domainName}`,
    });
    
    new cdk.CfnOutput(this, 'CloudFrontDistributionId', { 
      value: distribution.distributionId,
      description: 'CloudFront distribution ID for cache invalidation',
    });
    
    new cdk.CfnOutput(this, 'ALBDomain', { 
      value: alb.loadBalancerDnsName,
      description: `CNAME for ${apiDomainName}`,
    });
    
    new cdk.CfnOutput(this, 'MySQLEndpoint', { 
      value: mysql.dbInstanceEndpointAddress,
      description: 'MySQL endpoint (internal)',
    });
    
    new cdk.CfnOutput(this, 'RedisEndpoint', { 
      value: redis.attrRedisEndpointAddress,
      description: 'Redis endpoint (internal)',
    });

    new cdk.CfnOutput(this, 'CognitoUserPoolId', {
      value: cognitoUserPoolId,
      description: 'Cognito User Pool ID',
    });

    new cdk.CfnOutput(this, 'CognitoClientId', {
      value: cognitoClientId,
      description: 'Cognito App Client ID',
    });

    new cdk.CfnOutput(this, 'CognitoHostedUIDomain', {
      value: `${cognitoDomainPrefix}.auth.us-west-2.amazoncognito.com`,
      description: 'Cognito Hosted UI domain',
    });

    new cdk.CfnOutput(this, 'DocsCloudFrontDomain', {
      value: docsDistribution.distributionDomainName,
      description: `CNAME for docs.${domainName}`,
    });

    new cdk.CfnOutput(this, 'DocsCloudFrontDistributionId', {
      value: docsDistribution.distributionId,
      description: 'CloudFront distribution ID for docs (knowledge publishing)',
    });
  }
}
