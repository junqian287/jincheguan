"use client";

import Image from "next/image";
import {
  useState,
  type FormEvent,
  type HTMLInputTypeAttribute,
  type ReactNode,
} from "react";
import { Eye, EyeOff, Loader2 } from "lucide-react";
import { cn } from "@/shared/lib/utils";

const GoogleIcon = () => (
  <svg xmlns="http://www.w3.org/2000/svg" className="h-5 w-5" viewBox="0 0 48 48">
    <path
      fill="#FFC107"
      d="M43.611 20.083H42V20H24v8h11.303c-1.649 4.657-6.08 8-11.303 8-6.627 0-12-5.373-12-12s5.373-12 12-12c3.059 0 5.842 1.154 7.961 3.039l5.657-5.657C34.046 6.053 29.268 4 24 4 12.955 4 4 12.955 4 24s8.955 20 20 20 20-8.955 20-20c0-2.641-.21-5.236-.611-7.743z"
    />
    <path
      fill="#FF3D00"
      d="M6.306 14.691l6.571 4.819C14.655 15.108 18.961 12 24 12c3.059 0 5.842 1.154 7.961 3.039l5.657-5.657C34.046 6.053 29.268 4 24 4 16.318 4 9.656 8.337 6.306 14.691z"
    />
    <path
      fill="#4CAF50"
      d="M24 44c5.166 0 9.86-1.977 13.409-5.192l-6.19-5.238C29.211 35.091 26.715 36 24 36c-5.202 0-9.619-3.317-11.283-7.946l-6.522 5.025C9.505 39.556 16.227 44 24 44z"
    />
    <path
      fill="#1976D2"
      d="M43.611 20.083H42V20H24v8h11.303c-.792 2.237-2.231 4.166-4.087 5.571l6.19 5.238C42.022 35.026 44 30.038 44 24c0-2.641-.21-5.236-.611-7.743z"
    />
  </svg>
);

export interface Testimonial {
  avatarSrc: string;
  name: string;
  handle: string;
  text: string;
}

export interface SignInPageProps {
  title?: ReactNode;
  description?: ReactNode;
  heroImageSrc?: string;
  testimonials?: Testimonial[];
  onSignIn?: (event: FormEvent<HTMLFormElement>) => void | Promise<void>;
  onGoogleSignIn?: () => void;
  onResetPassword?: () => void;
  onCreateAccount?: () => void;
  errorMessage?: ReactNode;
  isSubmitting?: boolean;
  submitLabel?: ReactNode;
  googleLabel?: ReactNode;
  accountLabel?: ReactNode;
  accountPlaceholder?: string;
  accountInputType?: HTMLInputTypeAttribute;
  accountName?: string;
  passwordLabel?: ReactNode;
  passwordPlaceholder?: string;
  rememberMeLabel?: ReactNode;
  resetPasswordLabel?: ReactNode;
  dividerLabel?: ReactNode;
  createAccountPrompt?: ReactNode;
  createAccountLabel?: ReactNode;
  className?: string;
}

function GlassInputWrapper({
  children,
  className,
}: {
  children: ReactNode;
  className?: string;
}) {
  return (
    <div
      className={cn(
        "rounded-2xl border border-border bg-foreground/5 backdrop-blur-sm transition-colors focus-within:border-violet-400/70 focus-within:bg-violet-500/10",
        className
      )}
    >
      {children}
    </div>
  );
}

function TestimonialCard({
  testimonial,
  delay,
}: {
  testimonial: Testimonial;
  delay: string;
}) {
  return (
    <div
      className={cn(
        "animate-testimonial flex w-64 items-start gap-3 rounded-3xl border border-white/10 bg-card/40 p-5 backdrop-blur-xl",
        delay
      )}
    >
      <Image
        src={testimonial.avatarSrc}
        width={40}
        height={40}
        className="size-10 rounded-2xl object-cover"
        alt={`${testimonial.name} avatar`}
      />
      <div className="text-sm leading-snug">
        <p className="flex items-center gap-1 font-medium">{testimonial.name}</p>
        <p className="text-muted-foreground">{testimonial.handle}</p>
        <p className="mt-1 text-foreground/80">{testimonial.text}</p>
      </div>
    </div>
  );
}

export function SignInPage({
  title = (
    <span className="font-light tracking-tighter text-foreground">Welcome</span>
  ),
  description = "Access your account and continue your journey with us",
  heroImageSrc,
  testimonials = [],
  onSignIn,
  onGoogleSignIn,
  onResetPassword,
  onCreateAccount,
  errorMessage,
  isSubmitting = false,
  submitLabel = "Sign In",
  googleLabel = "Continue with Google",
  accountLabel = "Email Address",
  accountPlaceholder = "Enter your email address",
  accountInputType = "email",
  accountName = "email",
  passwordLabel = "Password",
  passwordPlaceholder = "Enter your password",
  rememberMeLabel = "Keep me signed in",
  resetPasswordLabel = "Reset password",
  dividerLabel = "Or continue with",
  createAccountPrompt = "New to our platform?",
  createAccountLabel = "Create Account",
  className,
}: SignInPageProps) {
  const [showPassword, setShowPassword] = useState(false);

  return (
    <div
      className={cn(
        "relative flex min-h-[100dvh] w-full flex-col overflow-hidden bg-background md:flex-row",
        "font-geist",
        className
      )}
    >
      <div className="pointer-events-none absolute inset-0 bg-[radial-gradient(circle_at_top_left,rgba(139,92,246,0.12),transparent_30%),radial-gradient(circle_at_bottom_right,rgba(59,130,246,0.08),transparent_28%)]" />

      <section className="relative z-10 flex flex-1 items-center justify-center p-8 md:p-10">
        <div className="w-full max-w-md">
          <div className="flex flex-col gap-6">
            <div className="space-y-3">
              <h1 className="animate-element animate-delay-100 text-4xl font-semibold leading-tight md:text-5xl">
                {title}
              </h1>
              <p className="animate-element animate-delay-200 text-muted-foreground">
                {description}
              </p>
            </div>

            <form className="space-y-5" onSubmit={onSignIn}>
              <div className="animate-element animate-delay-300">
                <label className="mb-2 block text-sm font-medium text-muted-foreground">
                  {accountLabel}
                </label>
                <GlassInputWrapper>
                  <input
                    name={accountName}
                    type={accountInputType}
                    placeholder={accountPlaceholder}
                    autoComplete="username"
                    required
                    autoCapitalize="none"
                    spellCheck={false}
                    className="w-full rounded-2xl bg-transparent p-4 text-sm focus:outline-none"
                  />
                </GlassInputWrapper>
              </div>

              <div className="animate-element animate-delay-400">
                <label className="mb-2 block text-sm font-medium text-muted-foreground">
                  {passwordLabel}
                </label>
                <GlassInputWrapper>
                  <div className="relative">
                    <input
                      name="password"
                      type={showPassword ? "text" : "password"}
                      placeholder={passwordPlaceholder}
                      autoComplete="current-password"
                      required
                      className="w-full rounded-2xl bg-transparent p-4 pr-12 text-sm focus:outline-none"
                    />
                    <button
                      type="button"
                      aria-label={showPassword ? "Hide password" : "Show password"}
                      onClick={() => setShowPassword((value) => !value)}
                      className="absolute inset-y-0 right-3 flex items-center"
                    >
                      {showPassword ? (
                        <EyeOff className="size-5 text-muted-foreground transition-colors hover:text-foreground" />
                      ) : (
                        <Eye className="size-5 text-muted-foreground transition-colors hover:text-foreground" />
                      )}
                    </button>
                  </div>
                </GlassInputWrapper>
              </div>

              {errorMessage ? (
                <div
                  className="animate-element rounded-2xl border border-destructive/20 bg-destructive/10 px-4 py-3 text-sm text-destructive"
                  style={{ animationDelay: "450ms" }}
                  role="alert"
                >
                  {errorMessage}
                </div>
              ) : null}

              <div className="animate-element animate-delay-500 flex items-center justify-between gap-4 text-sm">
                <label className="flex cursor-pointer items-center gap-3">
                  <input type="checkbox" name="rememberMe" className="custom-checkbox" />
                  <span className="text-foreground/90">{rememberMeLabel}</span>
                </label>
                <a
                  href="#"
                  onClick={(event) => {
                    event.preventDefault();
                    onResetPassword?.();
                  }}
                  className="text-violet-400 transition-colors hover:underline"
                >
                  {resetPasswordLabel}
                </a>
              </div>

              <button
                type="submit"
                disabled={isSubmitting}
                className="animate-element animate-delay-600 inline-flex w-full items-center justify-center gap-2 rounded-2xl bg-primary py-4 font-medium text-primary-foreground transition-colors hover:bg-primary/90 disabled:cursor-not-allowed disabled:opacity-70"
              >
                {isSubmitting ? <Loader2 className="size-5 animate-spin" /> : null}
                <span>{submitLabel}</span>
              </button>
            </form>

            <div className="animate-element animate-delay-700 relative flex items-center justify-center">
              <span className="w-full border-t border-border" />
              <span className="absolute bg-background px-4 text-sm text-muted-foreground">
                {dividerLabel}
              </span>
            </div>

            <button
              type="button"
              onClick={onGoogleSignIn}
              className="animate-element animate-delay-800 flex w-full items-center justify-center gap-3 rounded-2xl border border-border py-4 transition-colors hover:bg-secondary"
            >
              <GoogleIcon />
              <span>{googleLabel}</span>
            </button>

            <p className="animate-element animate-delay-900 text-center text-sm text-muted-foreground">
              {createAccountPrompt}{" "}
              <a
                href="#"
                onClick={(event) => {
                  event.preventDefault();
                  onCreateAccount?.();
                }}
                className="text-violet-400 transition-colors hover:underline"
              >
                {createAccountLabel}
              </a>
            </p>
          </div>
        </div>
      </section>

      {heroImageSrc ? (
        <section className="relative hidden flex-1 p-4 md:block">
          <div
            className="animate-slide-right animate-delay-300 absolute inset-4 rounded-3xl bg-cover bg-center"
            style={{ backgroundImage: `url(${heroImageSrc})` }}
          />
          <div className="pointer-events-none absolute inset-4 rounded-3xl bg-gradient-to-t from-black/25 via-black/5 to-transparent" />
          {testimonials.length > 0 ? (
            <div className="absolute bottom-8 left-1/2 flex w-full -translate-x-1/2 justify-center gap-4 px-8">
              <TestimonialCard testimonial={testimonials[0]} delay="animate-delay-1000" />
              {testimonials[1] ? (
                <div className="hidden xl:flex">
                  <TestimonialCard
                    testimonial={testimonials[1]}
                    delay="animate-delay-1200"
                  />
                </div>
              ) : null}
              {testimonials[2] ? (
                <div className="hidden 2xl:flex">
                  <TestimonialCard
                    testimonial={testimonials[2]}
                    delay="animate-delay-1400"
                  />
                </div>
              ) : null}
            </div>
          ) : null}
        </section>
      ) : null}
    </div>
  );
}
