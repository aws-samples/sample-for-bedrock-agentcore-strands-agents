#!/usr/bin/env node
import * as cdk from 'aws-cdk-lib';
import { Aspects } from 'aws-cdk-lib';
import { AwsSolutionsChecks } from 'cdk-nag';
import { ZmeadStack } from './zmead-stack';
import { AgentCoreStack } from './agentcore-stack';

const app = new cdk.App();

// Enable cdk-nag AWS Solutions checks
Aspects.of(app).add(new AwsSolutionsChecks({ verbose: true }));

// Main infrastructure stack
const zmeadStack = new ZmeadStack(app, 'ZmeadStack', {
  env: {
    account: process.env.CDK_DEFAULT_ACCOUNT,
    region: 'us-west-2',
  },
  domainName: 'zmead.com',
  apiDomainName: 'api.zmead.com',
  // CloudFront certificate must be in us-east-1
  cloudfrontCertificateArn: `arn:aws:acm:us-east-1:${process.env.CDK_DEFAULT_ACCOUNT}:certificate/${process.env.CLOUDFRONT_CERT_ID || 'REPLACE_ME'}`,
  // ALB certificate in us-west-2
  apiCertificateArn: `arn:aws:acm:us-west-2:${process.env.CDK_DEFAULT_ACCOUNT}:certificate/${process.env.API_CERT_ID || 'REPLACE_ME'}`,
  // AgentCore Runtime ARN (deployed via CLI)
  agentCoreRuntimeArn: process.env.AGENTCORE_RUNTIME_ARN,
  // Cognito resources
  cognitoUserPoolId: process.env.COGNITO_USER_POOL_ID || '<YOUR_USER_POOL_ID>',
  cognitoClientId: process.env.COGNITO_CLIENT_ID || '<YOUR_CLIENT_ID>',
  cognitoDomainPrefix: process.env.COGNITO_DOMAIN_PREFIX || 'zmead-auth',
});

// AgentCore Runtime stack (separate for independent deployment)
new AgentCoreStack(app, 'ZmeadAgentCoreStack', {
  env: {
    account: process.env.CDK_DEFAULT_ACCOUNT,
    region: 'us-west-2',
  },
  deliverablesBucketName: cdk.Fn.importValue('ZmeadDeliverablesBucketName'),
  agentName: 'zmead_agent',
});
