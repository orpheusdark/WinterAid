#!/usr/bin/env bash
# Run from the extracted project directory in AWS CloudShell.
set -euo pipefail
cd "$(dirname "$0")/.."
export AWS_REGION="${AWS_REGION:-ap-southeast-2}"
export AWS_DEFAULT_REGION="$AWS_REGION"
export AWS_PAGER=""
STACK="${WINTERAID_STACK:-winteraid-dev}"
command -v aws >/dev/null
command -v sam >/dev/null
command -v npm >/dev/null
node -e 'const [a,b]=process.versions.node.split(".").map(Number); if (!(a>=24 || a===22&&b>=12 || a===20&&b>=19)) throw Error("Use Node 22.12+ or Node 24 LTS before deploying")'
python3 -m pip install --user -r backend/requirements.txt
python3 -m unittest discover -s backend/tests -t backend -v
(cd frontend && npm ci && npm run build)
aws sts get-caller-identity --query Arn --output text
sam validate --template-file infrastructure/template.yaml --region "$AWS_REGION"
# Use the shared packager to include Linux wheels for the managed Python runtime.
python3 scripts/deploy_windows.py --stack "$STACK" --region "$AWS_REGION"
python3 scripts/seed_aws.py --stack "$STACK" --region "$AWS_REGION" --if-missing
python3 scripts/host_aws.py --stack "$STACK" --region "$AWS_REGION"
echo "Deployment finished. Recovery remains disabled until cloud expiry testing."
