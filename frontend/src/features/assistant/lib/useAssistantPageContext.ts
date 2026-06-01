"use client";

import { useMemo, useSyncExternalStore } from "react";
import {
  buildAssistantPageContext,
  getAssistantPageContextOverride,
  mergeAssistantPageContext,
  subscribeAssistantPageContextOverride,
  type SearchParamsLike,
} from "@/features/assistant/lib/pageContext";

export function useAssistantPageContext(pathname: string, searchParams: SearchParamsLike) {
  const override = useSyncExternalStore(
    subscribeAssistantPageContextOverride,
    getAssistantPageContextOverride,
    getAssistantPageContextOverride
  );

  return useMemo(
    () => mergeAssistantPageContext(buildAssistantPageContext(pathname, searchParams), override),
    [pathname, searchParams, override]
  );
}
