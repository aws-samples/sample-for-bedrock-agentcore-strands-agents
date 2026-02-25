#!/bin/bash
set -e

# Zmead AWS Deployment Script
# Usage: ./deploy.sh [infra|frontend|backend|backend-full|agent|all|status]

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(dirname "$SCRIPT_DIR")"

# Colors
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m'

log() { echo -e "${GREEN}[INFO]${NC} $1"; }
warn() { echo -e "${YELLOW}[WARN]${NC} $1"; }
error() { echo -e "${RED}[ERROR]${NC} $1"; exit 1; }

# Get stack outputs
get_output() {
  aws cloudformation describe-stacks \
    --stack-name ZmeadStack \
    --region us-west-2 \
    --query "Stacks[0].Outputs[?OutputKey=='$1'].OutputValue" \
    --output text 2>/dev/null
}

deploy_infra() {
  log "Deploying CDK infrastructure..."
  cd "$SCRIPT_DIR"
  npm install
  npx cdk deploy ZmeadStack --require-approval never
  
  log "Infrastructure deployed!"
  echo ""
  echo "=== DNS Configuration ==="
  echo "CloudFront: $(get_output CloudFrontDomain)"
  echo "  → CNAME zmead.com"
  echo "  → CNAME www.zmead.com"
  echo ""
  echo "Docs CloudFront: $(get_output DocsCloudFrontDomain)"
  echo "  → CNAME docs.zmead.com"
  echo ""
  echo "ALB: $(get_output ALBDomain)"
  echo "  → CNAME api.zmead.com"
  echo ""
}

deploy_frontend() {
  log "Building frontend..."
  cd "$PROJECT_ROOT/frontend"
  
  # Set production environment variables
  cat > .env.production << EOF
VITE_API_BASE_URL=${VITE_API_BASE_URL:-https://api.example.com/api}
VITE_WS_BASE_URL=${VITE_WS_BASE_URL:-wss://api.example.com/api/ws}
VITE_GOOGLE_CLIENT_ID=${VITE_GOOGLE_CLIENT_ID:-your-google-client-id}
VITE_GITHUB_CLIENT_ID=${VITE_GITHUB_CLIENT_ID:-your-github-client-id}
EOF
  
  npm install
  npm run build
  
  BUCKET=$(get_output FrontendBucketName)
  DIST_ID=$(get_output CloudFrontDistributionId)
  
  if [ -z "$BUCKET" ]; then
    error "Frontend bucket not found. Run './deploy.sh infra' first."
  fi
  
  log "Uploading to S3: $BUCKET"
  aws s3 sync dist/ "s3://$BUCKET" --delete
  
  log "Invalidating CloudFront cache..."
  aws cloudfront create-invalidation \
    --distribution-id "$DIST_ID" \
    --paths "/*" > /dev/null
  
  log "Frontend deployed!"
  echo "URL: https://zmead.com"
}

deploy_backend() {
  log "Triggering ECS rolling deployment..."
  
  # Get cluster and service names
  CLUSTER_ARN=$(aws ecs list-clusters --region us-west-2 --query "clusterArns[?contains(@, 'ZmeadStack')]" --output text 2>/dev/null)
  if [ -z "$CLUSTER_ARN" ]; then
    error "ECS cluster not found. Run './deploy.sh infra' first."
  fi
  
  SERVICE_ARN=$(aws ecs list-services --cluster "$CLUSTER_ARN" --region us-west-2 --query "serviceArns[0]" --output text 2>/dev/null)
  if [ -z "$SERVICE_ARN" ]; then
    error "ECS service not found."
  fi
  
  # Force new deployment (pulls latest image, no CloudFormation wait)
  aws ecs update-service \
    --cluster "$CLUSTER_ARN" \
    --service "$SERVICE_ARN" \
    --force-new-deployment \
    --region us-west-2 > /dev/null
  
  log "ECS deployment triggered! Rolling update in progress."
  echo "API URL: https://api.zmead.com"
  echo ""
  echo "Monitor progress:"
  echo "  aws ecs describe-services --cluster $CLUSTER_ARN --services $SERVICE_ARN --region us-west-2 --query 'services[0].deployments'"
}

deploy_backend_full() {
  log "Deploying backend via CDK (full stack update with env var changes)..."
  cd "$SCRIPT_DIR"
  npx cdk deploy ZmeadStack --require-approval never
  
  log "Backend deployed!"
  echo "API URL: https://api.zmead.com"
}

deploy_agent() {
  log "Deploying AgentCore Runtime agent (container mode)..."
  cd "$PROJECT_ROOT/backend"
  
  ACCOUNT_ID=$(aws sts get-caller-identity --query Account --output text)
  AGENT_ID="${AGENT_ID:-your-agent-runtime-id}"
  ECR_URI="${ACCOUNT_ID}.dkr.ecr.us-west-2.amazonaws.com/bedrock-agentcore-zmead_agent"
  ROLE_ARN="${AGENTCORE_ROLE_ARN:-arn:aws:iam::${ACCOUNT_ID}:role/your-agentcore-execution-role}"
  BUCKET=$(get_output DeliverablesBucketName)
  if [ -z "$BUCKET" ]; then
    BUCKET="${S3_BUCKET_NAME:-your-deliverables-bucket}"
  fi
  
  # Login to ECR
  log "Logging in to ECR..."
  aws ecr get-login-password --region us-west-2 | \
    docker login --username AWS --password-stdin "${ACCOUNT_ID}.dkr.ecr.us-west-2.amazonaws.com"
  
  # Build and push
  log "Building container image..."
  docker build --platform linux/arm64 -t "$ECR_URI:latest" -f Dockerfile.agentcore .
  
  log "Pushing to ECR..."
  docker push "$ECR_URI:latest"
  
  # Update AgentCore Runtime
  log "Updating AgentCore Runtime..."
  aws bedrock-agentcore-control update-agent-runtime \
    --agent-runtime-id "$AGENT_ID" \
    --role-arn "$ROLE_ARN" \
    --agent-runtime-artifact "{\"containerConfiguration\":{\"containerUri\":\"$ECR_URI:latest\"}}" \
    --network-configuration '{"networkMode":"PUBLIC"}' \
    --protocol-configuration '{"serverProtocol":"HTTP"}' \
    --environment-variables "{\"AWS_REGION\":\"us-west-2\",\"S3_REGION\":\"us-west-2\",\"S3_BUCKET_NAME\":\"$BUCKET\",\"BACKEND_API_URL\":\"${BACKEND_API_URL:-https://api.example.com/api}\",\"INTERNAL_API_KEY\":\"${INTERNAL_API_KEY:-change-me}\",\"AGENTCORE_MEMORY_ID\":\"${AGENTCORE_MEMORY_ID}\",\"AGENTCORE_MEMORY_REGION\":\"us-west-2\",\"CONVERSATIONAL_MODEL\":\"us.anthropic.claude-sonnet-4-6\"}" \
    --region us-west-2
  
  log "AgentCore Runtime agent deployed!"
  echo "ARN: arn:aws:bedrock-agentcore:us-west-2:${ACCOUNT_ID}:runtime/$AGENT_ID"
}

show_status() {
  echo "=== Zmead Stack Status ==="
  echo ""
  echo "Frontend Bucket: $(get_output FrontendBucketName)"
  echo "Deliverables Bucket: $(get_output DeliverablesBucketName)"
  echo "CloudFront: $(get_output CloudFrontDomain)"
  echo "Docs CloudFront: $(get_output DocsCloudFrontDomain)"
  echo "ALB: $(get_output ALBDomain)"
  echo "MySQL: $(get_output MySQLEndpoint)"
  echo "Redis: $(get_output RedisEndpoint)"
  echo ""
  echo "=== DNS Records to Configure ==="
  echo "zmead.com      → CNAME → $(get_output CloudFrontDomain)"
  echo "www.zmead.com  → CNAME → $(get_output CloudFrontDomain)"
  echo "api.zmead.com  → CNAME → $(get_output ALBDomain)"
  echo "docs.zmead.com → CNAME → $(get_output DocsCloudFrontDomain)"
}

case "${1:-all}" in
  infra)
    deploy_infra
    ;;
  frontend)
    deploy_frontend
    ;;
  backend)
    deploy_backend
    ;;
  backend-full)
    deploy_backend_full
    ;;
  agent)
    shift
    deploy_agent "$@"
    ;;
  all)
    deploy_infra
    deploy_frontend
    ;;
  status)
    show_status
    ;;
  *)
    echo "Usage: $0 [infra|frontend|backend|backend-full|agent|all|status]"
    echo ""
    echo "  infra        - Deploy CDK infrastructure (VPC, RDS, Redis, ECS, ALB, CloudFront)"
    echo "  frontend     - Build and deploy frontend to S3 + CloudFront"
    echo "  backend      - Fast ECS rolling deployment (force new deployment, ~10s)"
    echo "  backend-full - Full CDK deploy with env var updates (slow, use when changing config)"
    echo "  agent        - Deploy AgentCore Runtime agent via 'agentcore deploy' CLI"
    echo "  all          - Deploy everything (default)"
    echo "  status       - Show current stack outputs"
    exit 1
    ;;
esac
