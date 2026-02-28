# External Services Setup Guide

This guide walks you through setting up all external service accounts required by FullRestore. Complete these steps before running the application.

## Table of Contents

1. [GitHub OAuth App](#1-github-oauth-app)
2. [GitHub App](#2-github-app)
3. [Anthropic (Claude AI)](#3-anthropic-claude-ai)
4. [DigitalOcean](#4-digitalocean)
5. [Cloudflare (Optional)](#5-cloudflare-optional)
6. [AWS S3 (Production Only)](#6-aws-s3-production-only)

---

## 1. GitHub OAuth App

GitHub OAuth is used for user authentication (sign in with GitHub).

### Step 1: Create OAuth App

1. Go to [GitHub Developer Settings](https://github.com/settings/developers)
2. Click **OAuth Apps** in the left sidebar
3. Click **New OAuth App**

### Step 2: Fill in Application Details

| Field | Development Value | Production Value |
|-------|-------------------|------------------|
| Application name | `FullRestore Dev` | `FullRestore` |
| Homepage URL | `http://localhost:3000` | `https://your-domain.com` |
| Application description | (optional) | Your app description |
| Authorization callback URL | `http://localhost:3000/auth/callback` | `https://your-domain.com/auth/callback` |

### Step 3: Get Credentials

After creating the app:

1. Copy the **Client ID** - this goes in `GITHUB_CLIENT_ID`
2. Click **Generate a new client secret**
3. Copy the secret immediately (it won't be shown again) - this goes in `GITHUB_CLIENT_SECRET`

### Environment Variables

```bash
# backend/.env
GITHUB_CLIENT_ID=Iv1.a1b2c3d4e5f6g7h8
GITHUB_CLIENT_SECRET=your_client_secret_here

# frontend/.env.local
NEXT_PUBLIC_GITHUB_CLIENT_ID=Iv1.a1b2c3d4e5f6g7h8
```

---

## 2. GitHub App

The GitHub App provides repository access and webhook functionality for auto-deployment.

### Step 1: Create GitHub App

1. Go to [GitHub Apps Settings](https://github.com/settings/apps)
2. Click **New GitHub App**

### Step 2: Fill in Basic Information

| Field | Development Value | Production Value |
|-------|-------------------|------------------|
| GitHub App name | `fullrestore-dev` (must be unique) | `fullrestore` |
| Homepage URL | `http://localhost:3000` | `https://your-domain.com` |
| Callback URL | `http://localhost:3000/auth/callback` | `https://your-domain.com/auth/callback` |
| Setup URL (optional) | Leave empty | Leave empty |
| Webhook URL | `https://your-ngrok-url.ngrok.io/api/webhooks/github` | `https://your-domain.com/api/webhooks/github` |
| Webhook secret | Generate with: `openssl rand -hex 32` | Use a secure random value |

> **Note for Development**: GitHub webhooks require a public URL. Use [ngrok](https://ngrok.com/) or [localtunnel](https://localtunnel.github.io/www/) to expose your local server:
> ```bash
> ngrok http 8000
> ```

### Step 3: Set Permissions

Under **Repository permissions**:

| Permission | Access Level | Purpose |
|------------|--------------|---------|
| Contents | **Read & Write** | Read repository files, create branches, commit Terraform files |
| Metadata | Read-only | Access repository metadata |
| Pull requests | **Read & Write** | Create deployment PRs, merge approved PRs |
| Issues | **Write** | Post plan/apply/security comments on PRs |

Under **Account permissions**: None required

### Step 4: Subscribe to Events

Check the following events:

- [x] **Push** - Triggers auto-redeployment on code push
- [x] **Pull request** - Run terraform plan on PR creation/update
- [x] **Issue comment** - Handle `fullrestore plan/apply/destroy` commands
- [x] **Pull request review comment** - Also handle `fullrestore plan/apply/destroy` in inline review threads
- [x] **Pull request review** - Handle `fullrestore plan/apply/destroy` in review summaries
- [x] **Installation** - Track app installation status

### Step 5: Installation Settings

| Setting | Value |
|---------|-------|
| Where can this GitHub App be installed? | **Only on this account** (for development) or **Any account** (for production) |

### Step 6: Create the App

Click **Create GitHub App**

### Step 7: Get App ID

After creation, note the **App ID** displayed at the top of the settings page.

### Step 8: Generate Private Key

1. Scroll down to **Private keys**
2. Click **Generate a private key**
3. A `.pem` file will be downloaded
4. Store this file securely - you'll need it for the environment variable

### Step 9: Install the App

1. Go to your GitHub App's page
2. Click **Install App** in the left sidebar
3. Choose your account or organization
4. Select **All repositories** or choose specific repositories
5. Click **Install**

### Environment Variables

```bash
# backend/.env
GITHUB_APP_ID=123456
GITHUB_WEBHOOK_SECRET=your_webhook_secret_from_step_2

# For the private key, you have two options:

# Option A: Inline with escaped newlines (recommended for .env files)
GITHUB_APP_PRIVATE_KEY="-----BEGIN RSA PRIVATE KEY-----\nMIIEowIBAAKCAQEA...\n...\n-----END RSA PRIVATE KEY-----"

# Option B: Reference a file path (requires code modification)
# GITHUB_APP_PRIVATE_KEY_PATH=/path/to/private-key.pem
```

#### Converting PEM to Single Line

To convert your downloaded `.pem` file to a single line for `.env`:

```bash
# macOS/Linux
awk 'NF {sub(/\r/, ""); printf "%s\\n",$0;}' your-app-name.private-key.pem

# Or using sed
sed ':a;N;$!ba;s/\n/\\n/g' your-app-name.private-key.pem
```

---

## 3. Anthropic (Claude AI)

Claude 3.5 Sonnet powers the AI analysis that generates deployment intents.

### Step 1: Create Account

1. Go to [Anthropic Console](https://console.anthropic.com/)
2. Sign up or log in

### Step 2: Get API Key

1. Navigate to [API Keys](https://console.anthropic.com/settings/keys)
2. Click **Create Key**
3. Name it (e.g., `fullrestore-dev`)
4. Copy the key immediately (it won't be shown again)

### Step 3: Add Credits (if needed)

1. Go to [Plans & Billing](https://console.anthropic.com/settings/plans)
2. Add a payment method
3. Purchase credits or set up a monthly plan

### Pricing Reference

| Model | Input | Output |
|-------|-------|--------|
| Claude 4.5 Sonnet | $3.00 / 1M tokens | $15.00 / 1M tokens |

For repository analysis, typical usage is:
- Input: ~2,000-5,000 tokens per analysis
- Output: ~500-1,000 tokens per analysis
- Estimated cost: ~$0.01-0.03 per analysis

### Environment Variables

```bash
# backend/.env
ANTHROPIC_API_KEY=sk-ant-api03-xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx
ANTHROPIC_MODEL=claude-sonnet-4-5-20250929
```

---

## 4. DigitalOcean

DigitalOcean App Platform is a supported deployment target.

### Step 1: Create Account

1. Go to [DigitalOcean](https://www.digitalocean.com/)
2. Sign up or log in

### Step 2: Create API Token

1. Go to [API Tokens](https://cloud.digitalocean.com/account/api/tokens)
2. Click **Generate New Token**
3. Configure:
   - **Token name**: `fullrestore-dev`
   - **Expiration**: Choose based on your needs (No expiry for development)
   - **Scopes**: Select **Full Access** (Read and Write)
4. Click **Generate Token**
5. Copy the token immediately (it won't be shown again)

### Step 3: Note Your Team/Account ID (Optional)

If using team features:
1. Go to [Account Settings](https://cloud.digitalocean.com/account/team)
2. Note the Team ID if needed

### Pricing Reference

| Resource | Price |
|----------|-------|
| Basic App (512MB, 1 vCPU) | $5/month |
| Professional App (1GB, 1 vCPU) | $12/month |
| Production App (2GB, 2 vCPU) | $25/month |

### Where to Add Token

Users add their DigitalOcean tokens through the FullRestore UI:
1. Log in to FullRestore
2. Go to **Settings** > **Providers**
3. Click **Add Provider** > **DigitalOcean**
4. Paste the API token

The token is encrypted using AES-256-GCM before storage.

---

## 5. Cloudflare (Optional)

Cloudflare Pages and Workers are supported deployment targets for static sites and edge functions.

### Step 1: Create Account

1. Go to [Cloudflare](https://www.cloudflare.com/)
2. Sign up or log in

### Step 2: Get Account ID

1. Log in to the [Cloudflare Dashboard](https://dash.cloudflare.com/)
2. Select any domain (or create one)
3. In the right sidebar under **API**, find your **Account ID**
4. Copy it for later use

### Step 3: Create API Token

1. Go to [API Tokens](https://dash.cloudflare.com/profile/api-tokens)
2. Click **Create Token**
3. Click **Create Custom Token**
4. Configure:

| Setting | Value |
|---------|-------|
| Token name | `fullrestore-dev` |
| Permissions | Account > Cloudflare Pages > Edit |
|  | Account > Workers Scripts > Edit |
| Account Resources | Include > Your Account |
| Zone Resources | Include > All zones (or specific zones) |
| TTL | Set expiration if desired |

5. Click **Continue to summary**
6. Click **Create Token**
7. Copy the token immediately

### Pricing Reference

| Resource | Free Tier | Paid |
|----------|-----------|------|
| Cloudflare Pages | 500 builds/month, unlimited sites | Included in Pro+ |
| Workers | 100K requests/day | $5/month for 10M requests |

### Where to Add Credentials

Users add Cloudflare credentials through the FullRestore UI:
1. Log in to FullRestore
2. Go to **Settings** > **Providers**
3. Click **Add Provider** > **Cloudflare**
4. Enter:
   - API Token
   - Account ID

---

## 6. AWS S3 (Production Only)

For production deployments, AWS S3 is recommended over MinIO for Terraform state storage.

### Step 1: Create AWS Account

1. Go to [AWS](https://aws.amazon.com/)
2. Sign up or log in

### Step 2: Create IAM User

1. Go to [IAM Console](https://console.aws.amazon.com/iam/)
2. Click **Users** > **Add users**
3. Configure:
   - **User name**: `fullrestore-s3`
   - **Access type**: Programmatic access
4. Click **Next: Permissions**

### Step 3: Create Policy

1. Click **Attach policies directly**
2. Click **Create policy**
3. Use JSON editor and paste:

```json
{
    "Version": "2012-10-17",
    "Statement": [
        {
            "Effect": "Allow",
            "Action": [
                "s3:GetObject",
                "s3:PutObject",
                "s3:DeleteObject",
                "s3:ListBucket",
                "s3:GetBucketLocation"
            ],
            "Resource": [
                "arn:aws:s3:::fullrestore-tfstate",
                "arn:aws:s3:::fullrestore-tfstate/*",
                "arn:aws:s3:::fullrestore-sboms",
                "arn:aws:s3:::fullrestore-sboms/*",
                "arn:aws:s3:::fullrestore-exports",
                "arn:aws:s3:::fullrestore-exports/*"
            ]
        }
    ]
}
```

4. Name it `fullrestore-s3-policy`
5. Create and attach to the user

### Step 4: Get Access Keys

1. After creating the user, download the CSV or copy:
   - **Access Key ID**
   - **Secret Access Key**

### Step 5: Create S3 Buckets

1. Go to [S3 Console](https://console.aws.amazon.com/s3/)
2. Create three buckets:
   - `fullrestore-tfstate` (for Terraform state)
   - `fullrestore-sboms` (for SBOM storage)
   - `fullrestore-exports` (for infrastructure exports)

3. For each bucket, configure:
   - **Region**: Choose your preferred region (e.g., `us-east-1`)
   - **Block public access**: Enable all (keep private)
   - **Versioning**: Enable for `fullrestore-tfstate` (important for state recovery)
   - **Encryption**: Enable server-side encryption (SSE-S3 or SSE-KMS)

### Pricing Reference

| Service | Price |
|---------|-------|
| S3 Standard Storage | $0.023/GB/month |
| PUT/POST requests | $0.005 per 1,000 requests |
| GET requests | $0.0004 per 1,000 requests |

Estimated cost for typical usage: $1-5/month

### Environment Variables

```bash
# backend/.env (Production)
S3_ENDPOINT_URL=  # Leave empty for AWS (not MinIO)
S3_ACCESS_KEY=AKIAIOSFODNN7EXAMPLE
S3_SECRET_KEY=wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY
S3_REGION=us-east-1
S3_BUCKET_TFSTATE=fullrestore-tfstate
S3_BUCKET_SBOMS=fullrestore-sboms
S3_BUCKET_EXPORTS=fullrestore-exports
```

---

## Security Best Practices

### Credential Storage

1. **Never commit credentials** to version control
2. Use `.env` files for local development (add to `.gitignore`)
3. Use secret management for production:
   - AWS Secrets Manager
   - HashiCorp Vault
   - Kubernetes Secrets
   - Cloud provider secret stores

### Rotation Schedule

| Credential | Recommended Rotation |
|------------|---------------------|
| GitHub OAuth Secret | 90 days |
| GitHub App Private Key | 1 year |
| Anthropic API Key | 90 days |
| AWS Access Keys | 90 days |
| JWT Secret | 90 days |
| Encryption Key | 1 year (requires re-encryption) |

### Least Privilege

- GitHub App: Request only permissions needed for GitOps (Contents R/W, PRs R/W, Issues W, Metadata R)
- AWS IAM: Use the minimal policy provided above
- Cloudflare: Limit to specific accounts/zones if possible
- DigitalOcean: Consider read-only tokens for non-deployment operations

---

## Troubleshooting

### GitHub OAuth: "Redirect URI mismatch"

- Ensure the callback URL in GitHub matches exactly what's in your frontend
- Check for trailing slashes
- Verify protocol (http vs https)

### GitHub App: "Private key invalid"

- Ensure the entire key including headers is included
- Check for proper newline escaping (`\n`)
- Verify the key hasn't been regenerated

### Anthropic: "Invalid API key"

- API keys start with `sk-ant-`
- Ensure no extra whitespace
- Check your account has available credits

### DigitalOcean: "Unauthorized"

- Verify token has Full Access scope
- Check token hasn't expired
- Ensure token is for correct team/account

### AWS S3: "Access Denied"

- Verify bucket names match in both IAM policy and environment
- Check IAM user has the policy attached
- Ensure bucket region matches `S3_REGION`

---

## Quick Reference: All Environment Variables

```bash
# ============================================================
# REQUIRED FOR AUTHENTICATION
# ============================================================
GITHUB_CLIENT_ID=                    # GitHub OAuth App
GITHUB_CLIENT_SECRET=                # GitHub OAuth App

# ============================================================
# REQUIRED FOR REPOSITORY ACCESS
# ============================================================
GITHUB_APP_ID=                       # GitHub App
GITHUB_APP_PRIVATE_KEY=              # GitHub App (PEM format)
GITHUB_WEBHOOK_SECRET=               # GitHub App webhook

# ============================================================
# REQUIRED FOR AI ANALYSIS
# ============================================================
ANTHROPIC_API_KEY=                   # Anthropic Console
ANTHROPIC_MODEL=claude-sonnet-4-5-20250929

# ============================================================
# REQUIRED FOR OBJECT STORAGE
# ============================================================
# Development (MinIO via Docker Compose)
S3_ENDPOINT_URL=http://localhost:9000
S3_ACCESS_KEY=minioadmin
S3_SECRET_KEY=minioadmin

# Production (AWS S3)
# S3_ENDPOINT_URL=                   # Leave empty for AWS
# S3_ACCESS_KEY=                     # AWS IAM Access Key
# S3_SECRET_KEY=                     # AWS IAM Secret Key
# S3_REGION=us-east-1

S3_BUCKET_TFSTATE=fullrestore-tfstate
S3_BUCKET_SBOMS=fullrestore-sboms
S3_BUCKET_EXPORTS=fullrestore-exports

# ============================================================
# USER-PROVIDED (via UI, not .env)
# ============================================================
# DigitalOcean API Token - added in Settings > Providers
# Cloudflare API Token + Account ID - added in Settings > Providers
```
