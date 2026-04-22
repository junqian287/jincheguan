"use client";

import { SignInPage, type SignInPageProps, type Testimonial } from "@/components/ui/sign-in";

const sampleTestimonials: Testimonial[] = [
  {
    avatarSrc:
      "https://images.unsplash.com/photo-1494790108377-be9c29b29330?auto=format&fit=crop&w=320&q=80",
    name: "Sarah Chen",
    handle: "@sarahdigital",
    text: "Amazing platform! The user experience is seamless and the features are exactly what I needed.",
  },
  {
    avatarSrc:
      "https://images.unsplash.com/photo-1500648767791-00dcc994a43e?auto=format&fit=crop&w=320&q=80",
    name: "Marcus Johnson",
    handle: "@marcustech",
    text: "This service has transformed how I work. Clean design, powerful features, and excellent support.",
  },
  {
    avatarSrc:
      "https://images.unsplash.com/photo-1506794778202-cad84cf45f1d?auto=format&fit=crop&w=320&q=80",
    name: "David Martinez",
    handle: "@davidcreates",
    text: "I've tried many platforms, but this one stands out. Intuitive, reliable, and genuinely helpful for productivity.",
  },
];

const defaultHeroImage =
  "https://images.unsplash.com/photo-1522202176988-66273c2fd55f?auto=format&fit=crop&w=1800&q=80";

type SignInPageDemoProps = Omit<SignInPageProps, "heroImageSrc" | "testimonials"> & {
  heroImageSrc?: string;
  testimonials?: Testimonial[];
};

export default function SignInPageDemo({
  heroImageSrc = defaultHeroImage,
  testimonials = sampleTestimonials,
  ...props
}: SignInPageDemoProps) {
  return (
    <div className="bg-background text-foreground">
      <SignInPage
        heroImageSrc={heroImageSrc}
        testimonials={testimonials}
        {...props}
      />
    </div>
  );
}
