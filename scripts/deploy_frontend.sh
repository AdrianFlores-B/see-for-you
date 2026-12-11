#!/usr/bin/env bash
# Build the React app and publish it:  frontend/dist -> S3 -> CloudFront.
#
#   bash scripts/deploy_frontend.sh
#
# Run it after `sam deploy` (the stack creates the bucket and the CDN).
set -euo pipefail

STACK=pia-vision-assistant
REGION=us-east-1
cd "$(dirname "$0")/.."

# Read one value from the stack's "Outputs".
output() {
  aws cloudformation describe-stacks --stack-name "$STACK" --region "$REGION" \
    --query "Stacks[0].Outputs[?OutputKey=='$1'].OutputValue" --output text
}

BUCKET=$(output WebsiteBucketName)
DISTRIBUTION=$(output WebsiteDistributionId)
API_URL=$(output ApiUrl)
WEBSITE_URL=$(output WebsiteUrl)

echo "1/3 Building the frontend (API: $API_URL)"
(cd frontend && VITE_API_URL="$API_URL" npm run build)

echo "2/3 Uploading to s3://$BUCKET"
# Files in assets/ have a unique name per build: browsers may keep them a year.
aws s3 sync frontend/dist/assets "s3://$BUCKET/assets" --delete \
  --cache-control "public,max-age=31536000,immutable"
# Everything else keeps its name between builds (index.html, the service
# worker, the manifest, the icons), so browsers must always ask for it again.
aws s3 sync frontend/dist "s3://$BUCKET" --delete --exclude "assets/*" \
  --cache-control "no-cache"

echo "3/3 Clearing CloudFront's cache"
aws cloudfront create-invalidation --distribution-id "$DISTRIBUTION" --paths "/*" \
  --query "Invalidation.Status" --output text

echo "Done: $WEBSITE_URL"
