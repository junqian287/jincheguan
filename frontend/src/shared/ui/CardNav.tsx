"use client";

import Image from "next/image";
import Link from "next/link";
import {
  useCallback,
  useLayoutEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from "react";
import { ArrowUpRight } from "lucide-react";
import { gsap } from "gsap";
import { cn } from "@/shared/lib/utils";

const NAV_BAR_HEIGHT = 54;

type CardNavLink = {
  label: string;
  href: string;
  ariaLabel: string;
};

export type CardNavItem = {
  label: string;
  bgColor: string;
  textColor: string;
  links: CardNavLink[];
};

export interface CardNavProps {
  logo: string;
  logoAlt?: string;
  items: CardNavItem[];
  className?: string;
  ease?: string;
  baseColor?: string;
  menuColor?: string;
  buttonBgColor?: string;
  buttonTextColor?: string;
  ctaLabel?: string;
  ctaHref?: string;
  logoHref?: string;
}

function isExternalHref(href: string) {
  return /^(https?:|mailto:|tel:)/.test(href);
}

function CardLink({
  href,
  ariaLabel,
  className,
  children,
}: {
  href: string;
  ariaLabel: string;
  className: string;
  children: ReactNode;
}) {
  if (isExternalHref(href)) {
    return (
      <a
        href={href}
        aria-label={ariaLabel}
        className={className}
        target={href.startsWith("http") ? "_blank" : undefined}
        rel={href.startsWith("http") ? "noreferrer" : undefined}
      >
        {children}
      </a>
    );
  }

  return (
    <Link href={href} aria-label={ariaLabel} className={className}>
      {children}
    </Link>
  );
}

export default function CardNav({
  logo,
  logoAlt = "Logo",
  items,
  className = "",
  ease = "power3.out",
  baseColor = "#fff",
  menuColor,
  buttonBgColor = "#111",
  buttonTextColor = "#fff",
  ctaLabel,
  ctaHref,
  logoHref = "/",
}: CardNavProps) {
  const [isHamburgerOpen, setIsHamburgerOpen] = useState(false);
  const [isExpanded, setIsExpanded] = useState(false);
  const navRef = useRef<HTMLDivElement | null>(null);
  const cardsRef = useRef<Array<HTMLDivElement | null>>([]);
  const tlRef = useRef<gsap.core.Timeline | null>(null);

  const visibleItems = useMemo(() => items.slice(0, 3), [items]);

  const calculateHeight = useCallback(() => {
    const navEl = navRef.current;
    if (!navEl) return 232;

    const isMobile = window.matchMedia("(max-width: 768px)").matches;
    if (isMobile) {
      const contentEl = navEl.querySelector(".card-nav-content") as HTMLElement | null;
      if (contentEl) {
        const wasVisible = contentEl.style.visibility;
        const wasPointerEvents = contentEl.style.pointerEvents;
        const wasPosition = contentEl.style.position;
        const wasHeight = contentEl.style.height;

        contentEl.style.visibility = "visible";
        contentEl.style.pointerEvents = "auto";
        contentEl.style.position = "static";
        contentEl.style.height = "auto";

        void contentEl.offsetHeight;

        const topBar = NAV_BAR_HEIGHT;
        const padding = 14;
        const contentHeight = contentEl.scrollHeight;

        contentEl.style.visibility = wasVisible;
        contentEl.style.pointerEvents = wasPointerEvents;
        contentEl.style.position = wasPosition;
        contentEl.style.height = wasHeight;

        return topBar + contentHeight + padding;
      }
    }

    return 232;
  }, []);

  const createTimeline = useCallback(() => {
    const navEl = navRef.current;
    if (!navEl) return null;

    const cardElements = cardsRef.current.filter(
      (card): card is HTMLDivElement => Boolean(card)
    );

    gsap.set(navEl, { height: NAV_BAR_HEIGHT, overflow: "hidden" });
    gsap.set(cardElements, { y: 50, opacity: 0 });

    const tl = gsap.timeline({ paused: true });

    tl.to(navEl, {
      height: calculateHeight,
      duration: 0.4,
      ease,
    });

    tl.to(
      cardElements,
      { y: 0, opacity: 1, duration: 0.4, ease, stagger: 0.08 },
      "-=0.1"
    );

    return tl;
  }, [calculateHeight, ease]);

  useLayoutEffect(() => {
    const tl = createTimeline();
    tlRef.current = tl;

    return () => {
      tl?.kill();
      tlRef.current = null;
    };
  }, [createTimeline, visibleItems]);

  useLayoutEffect(() => {
    const handleResize = () => {
      if (!tlRef.current) return;

      tlRef.current.kill();
      const newTl = createTimeline();
      if (!newTl) return;

      if (isExpanded) {
        newTl.progress(1);
        gsap.set(navRef.current, { height: calculateHeight() });
      }

      tlRef.current = newTl;
    };

    window.addEventListener("resize", handleResize);
    return () => window.removeEventListener("resize", handleResize);
  }, [calculateHeight, createTimeline, isExpanded]);

  const toggleMenu = () => {
    const tl = tlRef.current;
    if (!tl) return;

    if (!isExpanded) {
      setIsHamburgerOpen(true);
      setIsExpanded(true);
      tl.play(0);
      return;
    }

    setIsHamburgerOpen(false);
    tl.eventCallback("onReverseComplete", () => setIsExpanded(false));
    tl.reverse();
  };

  const setCardRef = (index: number) => (element: HTMLDivElement | null) => {
    cardsRef.current[index] = element;
  };

  return (
    <div
        className={cn(
        "card-nav-container absolute left-1/2 top-[1em] z-[99] w-[84%] max-w-[760px] -translate-x-1/2 md:top-[1.6em]",
        className
      )}
    >
      <nav
        ref={navRef}
        className={cn(
          "card-nav relative block h-[54px] overflow-hidden rounded-xl border border-white/50 p-0 shadow-[0_18px_60px_rgba(15,23,42,0.12)] backdrop-blur-xl will-change-[height]",
          isExpanded ? "open" : ""
        )}
        style={{ backgroundColor: baseColor }}
      >
        <div className="card-nav-top absolute inset-x-0 top-0 z-[2] flex h-[54px] items-center justify-between p-1.5 pl-4 pr-1.5">
          <button
            type="button"
            className={cn(
              "hamburger-menu group order-2 flex h-full cursor-pointer flex-col items-center justify-center gap-[5px] md:order-none",
              isHamburgerOpen ? "open" : ""
            )}
            onClick={toggleMenu}
            aria-expanded={isExpanded}
            aria-controls="card-nav-content"
            aria-label={isExpanded ? "Close menu" : "Open menu"}
            style={{ color: menuColor || "#000" }}
          >
            <div
              className={cn(
                "hamburger-line h-[2px] w-[26px] origin-center bg-current transition-[transform,opacity,margin] duration-300 ease-linear group-hover:opacity-75",
                isHamburgerOpen ? "translate-y-[3.5px] rotate-45" : ""
              )}
            />
            <div
              className={cn(
                "hamburger-line h-[2px] w-[26px] origin-center bg-current transition-[transform,opacity,margin] duration-300 ease-linear group-hover:opacity-75",
                isHamburgerOpen ? "-translate-y-[3.5px] -rotate-45" : ""
              )}
            />
          </button>

          <div className="logo-container order-1 flex items-center md:absolute md:left-1/2 md:top-1/2 md:order-none md:-translate-x-1/2 md:-translate-y-1/2">
            <Link href={logoHref} aria-label="Go to home page">
              <Image
                src={logo}
                alt={logoAlt}
                width={152}
                height={32}
                priority
                unoptimized
                className="logo h-6 w-auto"
              />
            </Link>
          </div>

          {ctaLabel && ctaHref ? (
            <CardLink
              href={ctaHref}
              ariaLabel={ctaLabel}
              className="card-nav-cta-button hidden h-full items-center rounded-[calc(0.75rem-0.2rem)] border-0 font-medium transition-colors duration-300 md:inline-flex"
            >
              <span
                style={{
                  backgroundColor: buttonBgColor,
                  color: buttonTextColor,
                }}
                className="inline-flex h-full items-center rounded-[calc(0.75rem-0.2rem)] px-3.5 text-sm"
              >
                {ctaLabel}
              </span>
            </CardLink>
          ) : null}
        </div>

        <div
          id="card-nav-content"
          className={cn(
            "card-nav-content absolute inset-x-0 bottom-0 left-0 right-0 top-[54px] z-[1] flex flex-col items-stretch justify-start gap-2 p-1.5",
            isExpanded
              ? "visible pointer-events-auto"
              : "invisible pointer-events-none",
            "md:flex-row md:items-end md:gap-[12px]"
          )}
          aria-hidden={!isExpanded}
        >
          {visibleItems.map((item, index) => (
            <div
              key={`${item.label}-${index}`}
              className="nav-card relative flex h-auto min-h-[56px] min-w-0 flex-[1_1_auto] select-none flex-col gap-1.5 rounded-[calc(0.75rem-0.2rem)] p-[10px_14px] md:h-full md:min-h-0 md:flex-[1_1_0%]"
              ref={setCardRef(index)}
              style={{ backgroundColor: item.bgColor, color: item.textColor }}
            >
              <div className="nav-card-label text-[17px] font-normal tracking-[-0.4px] md:text-[20px]">
                {item.label}
              </div>
              <div className="nav-card-links mt-auto flex flex-col gap-[2px]">
                {item.links?.map((link, linkIndex) => (
                  <CardLink
                    key={`${link.label}-${linkIndex}`}
                    href={link.href}
                    ariaLabel={link.ariaLabel}
                    className="nav-card-link inline-flex items-center gap-[6px] text-[14px] no-underline transition-opacity duration-300 hover:opacity-75 md:text-[15px]"
                  >
                    <ArrowUpRight
                      className="nav-card-link-icon size-4 shrink-0"
                      aria-hidden="true"
                    />
                    {link.label}
                  </CardLink>
                ))}
              </div>
            </div>
          ))}
        </div>
      </nav>
    </div>
  );
}
