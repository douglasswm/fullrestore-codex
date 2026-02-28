/**
 * Landing page with Greptile-inspired warm cream aesthetic.
 * Features serif typography, [ BRACKETED ] section labels, and forest green accents.
 */

"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { ThemeToggle } from "@/components/theme/ThemeToggle";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import { AnimatedTerminal } from "@/components/ui/TerminalWindow";
import {
  deploymentDemoLines,
  features,
  stats,
  testimonials,
  supportedFrameworks,
} from "@/data/terminal-demo";
import { authService } from "@/services/auth";
import { useAuthStore } from "@/stores/authStore";

/** Maps feature color to Badge variant */
function getBadgeVariant(color: "green" | "blue" | "purple" | "orange") {
  const colorToVariant = {
    green: "success",
    blue: "info",
    purple: "default",
    orange: "warning",
  } as const;
  return colorToVariant[color];
}

/** GitHub logo SVG icon */
function GitHubIcon({ className }: { className?: string }) {
  return (
    <svg className={className} fill="currentColor" viewBox="0 0 24 24" aria-hidden="true">
      <path
        fillRule="evenodd"
        d="M12 2C6.477 2 2 6.484 2 12.017c0 4.425 2.865 8.18 6.839 9.504.5.092.682-.217.682-.483 0-.237-.008-.868-.013-1.703-2.782.605-3.369-1.343-3.369-1.343-.454-1.158-1.11-1.466-1.11-1.466-.908-.62.069-.608.069-.608 1.003.07 1.531 1.032 1.531 1.032.892 1.53 2.341 1.088 2.91.832.092-.647.35-1.088.636-1.338-2.22-.253-4.555-1.113-4.555-4.951 0-1.093.39-1.988 1.029-2.688-.103-.253-.446-1.272.098-2.65 0 0 .84-.27 2.75 1.026A9.564 9.564 0 0112 6.844c.85.004 1.705.115 2.504.337 1.909-1.296 2.747-1.027 2.747-1.027.546 1.379.202 2.398.1 2.651.64.7 1.028 1.595 1.028 2.688 0 3.848-2.339 4.695-4.566 4.943.359.309.678.92.678 1.855 0 1.338-.012 2.419-.012 2.747 0 .268.18.58.688.482A10.019 10.019 0 0022 12.017C22 6.484 17.522 2 12 2z"
        clipRule="evenodd"
      />
    </svg>
  );
}

export default function HomePage() {
  const router = useRouter();
  const { isAuthenticated } = useAuthStore();
  const [mounted, setMounted] = useState(false);

  useEffect(() => {
    setMounted(true);
    if (isAuthenticated) {
      router.push("/chat");
    }
  }, [isAuthenticated, router]);

  const handleLogin = () => {
    authService.initiateOAuth();
  };

  if (isAuthenticated) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-cream">
        <div className="h-8 w-8 animate-spin border-2 border-forest-500 border-t-transparent" />
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-cream">
      {/* Skip link */}
      <a
        href="#main-content"
        className="sr-only focus:not-sr-only focus:absolute focus:left-4 focus:top-4 focus:z-50 focus:bg-forest-500 focus:px-4 focus:py-2 focus:text-white"
      >
        Skip to main content
      </a>

      {/* Navigation */}
      <header className="sticky top-0 z-50 border-b border-cream-200 bg-cream/80 backdrop-blur-md">
        <div className="container mx-auto flex items-center justify-between px-4 py-4">
          <Link href="/" className="font-display text-2xl font-bold text-gray-900">
            FullRestore
          </Link>
          <nav className="hidden items-center gap-8 md:flex">
            <a
              href="#features"
              className="text-sm text-gray-600 transition-colors hover:text-forest-500"
            >
              Features
            </a>
            <a
              href="#how-it-works"
              className="text-sm text-gray-600 transition-colors hover:text-forest-500"
            >
              How it Works
            </a>
            <a
              href="https://docs.fullrestore.ai"
              className="text-sm text-gray-600 transition-colors hover:text-forest-500"
            >
              Docs
            </a>
          </nav>
          <div className="flex items-center gap-3">
            <ThemeToggle />
            <Button variant="outline" size="sm" onClick={handleLogin}>
              Sign In
            </Button>
            <Button variant="primary" size="sm" showArrow onClick={handleLogin}>
              Start Now
            </Button>
          </div>
        </div>
      </header>

      {/* Hero Section */}
      <main id="main-content" className="relative z-10">
        <section className="container mx-auto px-4 py-20 lg:py-32">
          <div className="grid items-center gap-12 lg:grid-cols-2 lg:gap-16">
            {/* Left: Copy */}
            <div className={`space-y-8 ${mounted ? "animate-fade-in-up" : "opacity-0"}`}>
              <Badge variant="section">SHIP FASTER</Badge>

              <h1 className="font-display text-4xl font-bold text-gray-900 md:text-5xl lg:text-6xl">
                Deploy to Production
                <br />
                <span className="text-forest-500">In Under 5 Minutes</span>
              </h1>

              <p className="max-w-xl text-lg text-gray-600">
                Connect your GitHub repo. Describe what you want. Watch your infrastructure come
                alive. No YAML. No Kubernetes expertise. Just ship.
              </p>

              <div className="flex flex-col gap-4 sm:flex-row">
                <Button size="lg" showArrow onClick={handleLogin}>
                  <GitHubIcon className="mr-2 h-5 w-5" />
                  Start Deploying Free
                </Button>
                <Button variant="secondary" size="lg">
                  <a href="#how-it-works">See How It Works</a>
                </Button>
              </div>

              <p className="text-sm text-gray-500">
                No credit card required · Free tier includes 3 deployments
              </p>
            </div>

            {/* Right: Terminal Demo */}
            <div className={`${mounted ? "animation-delay-300 animate-fade-in" : "opacity-0"}`}>
              <AnimatedTerminal lines={deploymentDemoLines} loop />
            </div>
          </div>
        </section>

        {/* Stats Section */}
        <section className="border-y border-cream-200 bg-white/50">
          <div className="container mx-auto px-4 py-12">
            <div className="grid grid-cols-2 gap-8 md:grid-cols-4">
              {stats.map((stat, index) => (
                <div
                  key={stat.label}
                  className={`text-center ${mounted ? "animate-fade-in-up" : "opacity-0"}`}
                  style={{ animationDelay: `${index * 100 + 400}ms` }}
                >
                  <div className="font-display text-3xl font-bold text-forest-500">
                    {stat.value}
                  </div>
                  <div className="mt-1 text-sm text-gray-500">{stat.label}</div>
                </div>
              ))}
            </div>
          </div>
        </section>

        {/* Features Section */}
        <section id="features" className="container mx-auto px-4 py-20 lg:py-32">
          <div className="mb-16 text-center">
            <Badge variant="section" className="mb-4">
              CAPABILITIES
            </Badge>
            <h2 className="font-display text-3xl font-bold text-gray-900 md:text-4xl">
              Infrastructure That Speaks
              <span className="text-forest-500"> Developer</span>
            </h2>
          </div>

          <div className="grid gap-6 md:grid-cols-2 lg:grid-cols-4">
            {features.map((feature, index) => (
              <Card
                key={feature.title}
                variant="feature"
                className={`${mounted ? "animate-fade-in-up" : "opacity-0"}`}
                style={{ animationDelay: `${index * 100}ms` }}
              >
                <Badge variant={getBadgeVariant(feature.color)} className="mb-4">
                  {feature.badge}
                </Badge>
                <h3 className="mb-2 text-lg font-semibold text-gray-900 transition-colors group-hover:text-forest-500">
                  {feature.title}
                </h3>
                <p className="text-sm text-gray-600">{feature.description}</p>
              </Card>
            ))}
          </div>
        </section>

        {/* How It Works Section */}
        <section id="how-it-works" className="border-y border-cream-200 bg-white/30">
          <div className="container mx-auto px-4 py-20 lg:py-32">
            <div className="mb-16 text-center">
              <Badge variant="section" className="mb-4">
                WORKFLOW
              </Badge>
              <h2 className="font-display text-3xl font-bold text-gray-900 md:text-4xl">
                Three Commands to
                <span className="text-forest-500"> Production</span>
              </h2>
            </div>

            <div className="grid gap-8 lg:grid-cols-3">
              {[
                {
                  step: "01",
                  title: "Connect",
                  code: "fullrestore connect github:you/repo",
                  description:
                    "Link your GitHub repository. We auto-detect your framework, dependencies, and optimal configuration.",
                },
                {
                  step: "02",
                  title: "Configure",
                  code: '"Deploy to AWS with a PostgreSQL database"',
                  description:
                    "Describe your infrastructure needs in plain English. Or use our interactive wizard for guided setup.",
                },
                {
                  step: "03",
                  title: "Deploy",
                  code: "fullrestore deploy --production",
                  description:
                    "One command. We generate Terraform, provision infrastructure, build your app, and ship it live.",
                },
              ].map((item) => (
                <div key={item.step} className="relative">
                  <div className="absolute -left-2 -top-4 font-display text-6xl font-bold text-forest-100">
                    {item.step}
                  </div>
                  <div className="relative pt-8">
                    <h3 className="mb-3 font-display text-xl font-semibold text-gray-900">
                      {item.title}
                    </h3>
                    <code className="mb-4 block border border-forest-200 bg-white px-4 py-3 font-mono text-sm text-forest-600">
                      {item.code}
                    </code>
                    <p className="text-gray-600">{item.description}</p>
                  </div>
                </div>
              ))}
            </div>
          </div>
        </section>

        {/* Testimonials Section */}
        <section className="container mx-auto px-4 py-20 lg:py-32">
          <div className="mb-16 text-center">
            <Badge variant="section" className="mb-4">
              TESTIMONIALS
            </Badge>
            <h2 className="font-display text-3xl font-bold text-gray-900 md:text-4xl">
              Loved by
              <span className="text-forest-500"> Engineers</span>
            </h2>
          </div>

          <div className="grid gap-6 md:grid-cols-3">
            {testimonials.map((testimonial) => (
              <Card key={testimonial.author} variant="default" className="flex flex-col">
                <blockquote className="mb-6 flex-1 text-gray-700">
                  &ldquo;{testimonial.quote}&rdquo;
                </blockquote>
                <div className="flex items-center gap-3">
                  <div className="flex h-10 w-10 items-center justify-center bg-forest-100">
                    <span className="font-mono text-sm font-semibold text-forest-600">
                      {testimonial.author
                        .split(" ")
                        .map((n) => n[0])
                        .join("")}
                    </span>
                  </div>
                  <div>
                    <div className="font-medium text-gray-900">{testimonial.author}</div>
                    <div className="text-sm text-gray-500">
                      {testimonial.role}, {testimonial.company}
                    </div>
                  </div>
                </div>
              </Card>
            ))}
          </div>
        </section>

        {/* Supported Frameworks */}
        <section className="border-y border-cream-200 bg-white/30">
          <div className="container mx-auto px-4 py-16">
            <div className="mb-8 text-center">
              <h2 className="text-lg text-gray-600">Works with your favorite frameworks</h2>
            </div>
            <div className="flex flex-wrap justify-center gap-4">
              {supportedFrameworks.map((framework) => (
                <div
                  key={framework}
                  className="border border-gray-200 bg-white px-4 py-2 text-sm text-gray-600 transition-colors hover:border-forest-300 hover:text-forest-600"
                >
                  {framework}
                </div>
              ))}
            </div>
          </div>
        </section>

        {/* Final CTA Section */}
        <section className="container mx-auto px-4 py-20 lg:py-32">
          <div className="relative overflow-hidden border border-forest-200 bg-gradient-to-br from-white to-cream p-12 text-center lg:p-20">
            {/* Subtle glow effect */}
            <div
              className="bg-gradient-radial absolute inset-0 from-forest-50 via-transparent to-transparent opacity-50"
              aria-hidden="true"
            />

            <div className="relative z-10">
              <h2 className="mb-6 font-display text-3xl font-bold text-gray-900 md:text-4xl lg:text-5xl">
                Ready to
                <span className="text-forest-500"> Ship</span>?
              </h2>
              <p className="mx-auto mb-8 max-w-2xl text-lg text-gray-600">
                Join thousands of developers who&apos;ve ditched complex CI/CD pipelines for
                something that just works.
              </p>
              <Button size="lg" showArrow onClick={handleLogin}>
                <GitHubIcon className="mr-2 h-5 w-5" />
                Start Deploying Free
              </Button>
            </div>
          </div>
        </section>
      </main>

      {/* Footer */}
      <footer className="border-t border-cream-200 bg-white/50">
        <div className="container mx-auto px-4 py-12">
          <div className="grid gap-8 md:grid-cols-4">
            {/* Brand */}
            <div>
              <div className="mb-4 font-display text-xl font-bold text-gray-900">FullRestore</div>
              <p className="text-sm text-gray-500">
                Natural Language to Infrastructure. Deploy faster, ship smarter.
              </p>
            </div>

            {/* Product */}
            <div>
              <div className="mb-4 font-mono text-xs font-semibold uppercase tracking-wider text-gray-400">
                Product
              </div>
              <ul className="space-y-2 text-sm">
                <li>
                  <a href="#features" className="text-gray-600 hover:text-forest-500">
                    Features
                  </a>
                </li>
                <li>
                  <a
                    href="https://docs.fullrestore.ai"
                    className="text-gray-600 hover:text-forest-500"
                  >
                    Documentation
                  </a>
                </li>
                <li>
                  <a href="/pricing" className="text-gray-600 hover:text-forest-500">
                    Pricing
                  </a>
                </li>
              </ul>
            </div>

            {/* Company */}
            <div>
              <div className="mb-4 font-mono text-xs font-semibold uppercase tracking-wider text-gray-400">
                Company
              </div>
              <ul className="space-y-2 text-sm">
                <li>
                  <a href="/about" className="text-gray-600 hover:text-forest-500">
                    About
                  </a>
                </li>
                <li>
                  <a href="/blog" className="text-gray-600 hover:text-forest-500">
                    Blog
                  </a>
                </li>
                <li>
                  <a href="/careers" className="text-gray-600 hover:text-forest-500">
                    Careers
                  </a>
                </li>
              </ul>
            </div>

            {/* Legal */}
            <div>
              <div className="mb-4 font-mono text-xs font-semibold uppercase tracking-wider text-gray-400">
                Legal
              </div>
              <ul className="space-y-2 text-sm">
                <li>
                  <a href="/privacy" className="text-gray-600 hover:text-forest-500">
                    Privacy
                  </a>
                </li>
                <li>
                  <a href="/terms" className="text-gray-600 hover:text-forest-500">
                    Terms
                  </a>
                </li>
              </ul>
            </div>
          </div>

          <div className="mt-12 flex flex-col items-center justify-between gap-4 border-t border-cream-200 pt-8 md:flex-row">
            <div className="text-sm text-gray-400">
              © 2025 FullRestore. Natural Language to Infrastructure.
            </div>
            <div className="flex items-center gap-4">
              <a
                href="https://github.com/fullrestore"
                className="text-gray-400 transition-colors hover:text-forest-500"
                aria-label="GitHub"
              >
                <GitHubIcon className="h-5 w-5" />
              </a>
              <a
                href="https://twitter.com/fullrestore"
                className="text-gray-400 transition-colors hover:text-forest-500"
                aria-label="Twitter"
              >
                <svg className="h-5 w-5" fill="currentColor" viewBox="0 0 24 24" aria-hidden="true">
                  <path d="M18.244 2.25h3.308l-7.227 8.26 8.502 11.24H16.17l-5.214-6.817L4.99 21.75H1.68l7.73-8.835L1.254 2.25H8.08l4.713 6.231zm-1.161 17.52h1.833L7.084 4.126H5.117z" />
                </svg>
              </a>
            </div>
          </div>
        </div>
      </footer>
    </div>
  );
}
