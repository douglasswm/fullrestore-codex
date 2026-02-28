export const deploymentDemoLines = [
  {
    prompt: "~",
    command: "fullrestore init my-app",
    output: "Initializing FullRestore project...\n✓ Created fullrestore.config.json",
    delay: 0,
  },
  {
    prompt: "~",
    command: "fullrestore connect github:acme/my-app",
    output: "✓ Connected to acme/my-app\n✓ Detected: Next.js 14 with TypeScript",
    delay: 800,
  },
  {
    prompt: "~",
    command: "fullrestore deploy --provider aws --region us-east-1",
    output: `Generating infrastructure...
✓ VPC configuration
✓ ECS Fargate cluster
✓ Application Load Balancer
✓ Route53 DNS records

Deploying...`,
    delay: 800,
  },
  {
    prompt: "~",
    command: "",
    output: `✓ Infrastructure provisioned in 47s
✓ Container built and pushed
✓ Service healthy

🚀 Live at: https://my-app.fullrestore.app`,
    delay: 1500,
  },
];

export const features = [
  {
    title: "Natural Language",
    badge: "AI-POWERED",
    description:
      "Describe your infrastructure needs in plain English. Our AI translates to production-ready Terraform.",
    color: "green" as const,
  },
  {
    title: "Multi-Cloud",
    badge: "PROVIDERS",
    description:
      "Deploy to AWS, GCP, Azure, DigitalOcean, or Cloudflare. Switch providers without rewriting config.",
    color: "blue" as const,
  },
  {
    title: "Secure by Default",
    badge: "DEVSECOPS",
    description:
      "Built-in secrets scanning, SBOM generation, and compliance checks. Ship safely, automatically.",
    color: "purple" as const,
  },
  {
    title: "One Command",
    badge: "DEPLOY",
    description: "From git push to live URL in under 5 minutes. No Kubernetes knowledge required.",
    color: "orange" as const,
  },
];

export const stats = [
  { value: "< 5min", label: "Average deploy time" },
  { value: "99.9%", label: "Uptime SLA" },
  { value: "50+", label: "Supported frameworks" },
  { value: "24/7", label: "Automated monitoring" },
];

export const testimonials = [
  {
    quote: "We cut our deployment pipeline from 45 minutes to under 5. FullRestore just works.",
    author: "Sarah Chen",
    role: "CTO",
    company: "TechScale",
  },
  {
    quote: "Finally, infrastructure that speaks developer. No more YAML nightmares.",
    author: "Marcus Rodriguez",
    role: "Lead Engineer",
    company: "Buildfast",
  },
  {
    quote: "The AI actually understands what I need. It's like having a DevOps team on demand.",
    author: "Emily Park",
    role: "Founder",
    company: "Launchpad",
  },
];

export const supportedFrameworks = [
  "Next.js",
  "Nuxt",
  "Remix",
  "Astro",
  "SvelteKit",
  "React",
  "Vue",
  "Express",
  "FastAPI",
  "Django",
  "Rails",
  "Go",
];
