#!/usr/bin/env bash
# Point the public address (Cloudflare Pages) at the current load balancer.
# Run it after every `terraform apply` that creates the environment: the load
# balancer gets a new name each time. Needs AWS credentials and `wrangler login`.
set -euo pipefail
export MSYS_NO_PATHCONV=1 AWS_REGION="${AWS_REGION:-us-east-1}"
cd "$(dirname "$0")/../edge"
wrangler() { npx --yes wrangler@4 "$@"; }

ORIGIN=$(aws ssm get-parameter --name /epiconnect/deploy/origin_url --query Parameter.Value --output text)
printf '%s' "$ORIGIN" | wrangler pages secret put ORIGIN --project-name epiconnect
# Piped straight from Secrets Manager: never printed or written to disk
aws secretsmanager get-secret-value --secret-id epiconnect/app --query SecretString --output text \
  | node -e 'let s="";process.stdin.on("data",d=>s+=d).on("end",()=>process.stdout.write(JSON.parse(s).EDGE_SECRET))' \
  | wrangler pages secret put EDGE_SECRET --project-name epiconnect
wrangler pages deploy --project-name epiconnect --branch main --commit-dirty=true
