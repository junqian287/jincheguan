"use client";

import { type CSSProperties, type MouseEvent, type PointerEvent, useEffect, useRef, useState } from "react";
import { Bot, Grip, Sparkles } from "lucide-react";
import { AssistantStockInPanel } from "@/features/assistant/components";

const STORAGE_KEY = "jincheguan.assistantFloat.v1";
const BUTTON_SIZE = 58;

type FloatPosition = {
  x: number;
  y: number;
};

export function AssistantFloatingEntry() {
  const [mounted, setMounted] = useState(false);
  const [open, setOpen] = useState(false);
  const [position, setPosition] = useState<FloatPosition>({ x: 0, y: 0 });
  const latestPositionRef = useRef<FloatPosition>({ x: 0, y: 0 });
  const suppressClickRef = useRef(false);
  const ignoreMouseFallbackRef = useRef(false);
  const dragRef = useRef<{
    kind: "pointer" | "mouse";
    pointerId?: number;
    startX: number;
    startY: number;
    originX: number;
    originY: number;
    moved: boolean;
  } | null>(null);

  useEffect(() => {
    const defaultPosition = {
      x: Math.max(16, window.innerWidth - BUTTON_SIZE - 28),
      y: Math.max(80, window.innerHeight - BUTTON_SIZE - 28),
    };
    try {
      const raw = window.localStorage.getItem(STORAGE_KEY);
      const parsed = raw ? (JSON.parse(raw) as FloatPosition) : null;
      const next = parsed ? clampPosition(parsed) : defaultPosition;
      latestPositionRef.current = next;
      setPosition(next);
    } catch {
      latestPositionRef.current = defaultPosition;
      setPosition(defaultPosition);
    }
    setMounted(true);
  }, []);

  useEffect(() => {
    if (!mounted) return;
    function handleResize() {
      setPosition((current) => {
        const next = clampPosition(current);
        latestPositionRef.current = next;
        storePosition(next);
        return next;
      });
    }
    window.addEventListener("resize", handleResize);
    return () => window.removeEventListener("resize", handleResize);
  }, [mounted]);

  function storePosition(next: FloatPosition) {
    try {
      window.localStorage.setItem(STORAGE_KEY, JSON.stringify(next));
    } catch {
      // position persistence is a convenience only
    }
  }

  function handlePointerDown(event: PointerEvent<HTMLButtonElement>) {
    event.currentTarget.setPointerCapture(event.pointerId);
    ignoreMouseFallbackRef.current = true;
    beginDrag("pointer", event.clientX, event.clientY, event.pointerId);
  }

  function handlePointerMove(event: PointerEvent<HTMLButtonElement>) {
    updateDrag("pointer", event.clientX, event.clientY, event.pointerId);
  }

  function handlePointerUp(event: PointerEvent<HTMLButtonElement>) {
    finishDrag("pointer", event.clientX, event.clientY, event.pointerId);
    window.setTimeout(() => {
      ignoreMouseFallbackRef.current = false;
    }, 0);
  }

  function handlePointerCancel(event: PointerEvent<HTMLButtonElement>) {
    cancelDrag("pointer", event.pointerId);
    window.setTimeout(() => {
      ignoreMouseFallbackRef.current = false;
    }, 0);
  }

  function handleMouseDown(event: MouseEvent<HTMLButtonElement>) {
    if (ignoreMouseFallbackRef.current) return;
    event.preventDefault();
    beginDrag("mouse", event.clientX, event.clientY);
    window.addEventListener("mousemove", handleWindowMouseMove);
    window.addEventListener("mouseup", handleWindowMouseUp, { once: true });
  }

  function handleWindowMouseMove(event: globalThis.MouseEvent) {
    updateDrag("mouse", event.clientX, event.clientY);
  }

  function handleWindowMouseUp(event: globalThis.MouseEvent) {
    window.removeEventListener("mousemove", handleWindowMouseMove);
    finishDrag("mouse", event.clientX, event.clientY);
  }

  function handleClick() {
    if (suppressClickRef.current) return;
    setOpen((current) => !current);
  }

  function beginDrag(kind: "pointer" | "mouse", clientX: number, clientY: number, pointerId?: number) {
    dragRef.current = {
      kind,
      pointerId,
      startX: clientX,
      startY: clientY,
      originX: latestPositionRef.current.x,
      originY: latestPositionRef.current.y,
      moved: false,
    };
  }

  function updateDrag(kind: "pointer" | "mouse", clientX: number, clientY: number, pointerId?: number) {
    const drag = dragRef.current;
    if (!drag || drag.kind !== kind || drag.pointerId !== pointerId) return;
    const deltaX = clientX - drag.startX;
    const deltaY = clientY - drag.startY;
    if (Math.abs(deltaX) + Math.abs(deltaY) > 6) {
      drag.moved = true;
    }
    const next = clampPosition({ x: drag.originX + deltaX, y: drag.originY + deltaY });
    latestPositionRef.current = next;
    setPosition(next);
  }

  function finishDrag(kind: "pointer" | "mouse", clientX: number, clientY: number, pointerId?: number) {
    const drag = dragRef.current;
    if (!drag || drag.kind !== kind || drag.pointerId !== pointerId) return;
    updateDrag(kind, clientX, clientY, pointerId);
    dragRef.current = null;
    const next = clampPosition(latestPositionRef.current);
    latestPositionRef.current = next;
    setPosition(next);
    storePosition(next);
    suppressClickRef.current = true;
    window.setTimeout(() => {
      suppressClickRef.current = false;
    }, 0);
    if (!drag.moved) {
      setOpen((current) => !current);
    }
  }

  function cancelDrag(kind: "pointer" | "mouse", pointerId?: number) {
    const drag = dragRef.current;
    if (!drag || drag.kind !== kind || drag.pointerId !== pointerId) return;
    dragRef.current = null;
  }

  if (!mounted) return null;

  const panelStyle = getPanelStyle(position);

  return (
    <>
      {open ? (
        <div
          className="fixed z-[70] h-[min(640px,calc(100vh-32px))] w-[min(440px,calc(100vw-24px))] overflow-hidden rounded-xl border border-[var(--color-hairline)] bg-[var(--color-surface)] shadow-[0_24px_80px_rgb(15_23_42_/_0.24)]"
          style={panelStyle}
        >
          <AssistantStockInPanel compact onClose={() => setOpen(false)} />
        </div>
      ) : null}
      <button
        type="button"
        aria-label="金车管 AI 助手"
        title="金车管 AI 助手"
        onPointerDown={handlePointerDown}
        onPointerMove={handlePointerMove}
        onPointerUp={handlePointerUp}
        onPointerCancel={handlePointerCancel}
        onMouseDown={handleMouseDown}
        onClick={handleClick}
        className="fixed z-[80] flex h-[58px] w-[58px] touch-none select-none items-center justify-center rounded-full border border-white/60 bg-[var(--color-ink)] text-white shadow-[0_18px_44px_rgb(15_23_42_/_0.28)] transition-transform hover:scale-[1.03] active:scale-[0.98]"
        style={{ left: position.x, top: position.y }}
      >
        <Sparkles size={16} className="absolute left-2 top-2 text-[var(--color-accent)]" />
        <Bot size={24} />
        <Grip size={13} className="absolute bottom-2 right-2 text-white/55" />
      </button>
    </>
  );
}

function clampPosition(position: FloatPosition): FloatPosition {
  if (typeof window === "undefined") return position;
  const margin = 10;
  return {
    x: Math.min(Math.max(position.x, margin), Math.max(margin, window.innerWidth - BUTTON_SIZE - margin)),
    y: Math.min(Math.max(position.y, margin), Math.max(margin, window.innerHeight - BUTTON_SIZE - margin)),
  };
}

function getPanelStyle(position: FloatPosition): CSSProperties {
  if (typeof window === "undefined") return {};
  const panelWidth = Math.min(440, window.innerWidth - 24);
  const panelHeight = Math.min(640, window.innerHeight - 32);
  const left =
    position.x + BUTTON_SIZE / 2 > window.innerWidth / 2
      ? Math.max(12, position.x + BUTTON_SIZE - panelWidth)
      : Math.min(window.innerWidth - panelWidth - 12, position.x);
  const top =
    position.y + BUTTON_SIZE / 2 > window.innerHeight / 2
      ? Math.max(12, position.y - panelHeight - 10)
      : Math.min(window.innerHeight - panelHeight - 12, position.y + BUTTON_SIZE + 10);
  return { left, top };
}
