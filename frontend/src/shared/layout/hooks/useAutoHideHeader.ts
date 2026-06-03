"use client";

import { useEffect, useState, type RefObject } from "react";

interface UseAutoHideHeaderOptions {
  scrollRootRef?: RefObject<HTMLElement | null>;
  enabled?: boolean;
  delta?: number;
  revealOffset?: number;
}

function getScrollTop(scrollRoot: HTMLElement | null) {
  return scrollRoot ? scrollRoot.scrollTop : window.scrollY;
}

export function useAutoHideHeader({
  scrollRootRef,
  enabled = true,
  delta = 10,
  revealOffset = 72,
}: UseAutoHideHeaderOptions = {}) {
  const [hidden, setHidden] = useState(false);

  useEffect(() => {
    if (!enabled) {
      setHidden(false);
      return;
    }

    const reducedMotionQuery = window.matchMedia("(prefers-reduced-motion: reduce)");
    if (reducedMotionQuery.matches) {
      setHidden(false);
      return;
    }

    const scrollRoot = scrollRootRef?.current ?? null;
    const target: HTMLElement | Window = scrollRoot ?? window;
    let lastTop = getScrollTop(scrollRoot);
    let frame = 0;

    function syncVisibility() {
      frame = 0;
      const top = getScrollTop(scrollRoot);

      if (reducedMotionQuery.matches) {
        setHidden(false);
        lastTop = top;
        return;
      }

      const diff = top - lastTop;

      if (top <= revealOffset) {
        setHidden(false);
      } else if (diff > delta) {
        setHidden(true);
      } else if (diff < -delta) {
        setHidden(false);
      }

      lastTop = top;
    }

    function handleScroll() {
      if (frame) return;
      frame = window.requestAnimationFrame(syncVisibility);
    }

    function handleReducedMotionChange() {
      lastTop = getScrollTop(scrollRoot);
      if (reducedMotionQuery.matches) {
        setHidden(false);
      }
    }

    target.addEventListener("scroll", handleScroll, { passive: true });
    reducedMotionQuery.addEventListener("change", handleReducedMotionChange);

    return () => {
      if (frame) window.cancelAnimationFrame(frame);
      target.removeEventListener("scroll", handleScroll);
      reducedMotionQuery.removeEventListener("change", handleReducedMotionChange);
    };
  }, [delta, enabled, revealOffset, scrollRootRef]);

  return hidden;
}
