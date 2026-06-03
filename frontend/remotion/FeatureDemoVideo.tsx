import type { CSSProperties } from "react";
import {
  AbsoluteFill,
  Easing,
  Img,
  interpolate,
  staticFile,
  useCurrentFrame,
  useVideoConfig,
} from "remotion";

type Feature = "inventory" | "procurement" | "assistant" | "vehicle-status" | "finance";

type FeatureDemoVideoProps = {
  feature: Feature;
};

type Point = {
  x: number;
  y: number;
};

type ClickPoint = Point & {
  at: number;
};

type FocusArea = {
  at: number;
  until: number;
  x: number;
  y: number;
  width: number;
  height: number;
  label: string;
};

type DemoConfig = {
  screenshot: string;
  cursor: {
    seconds: number[];
    points: Point[];
    clicks: ClickPoint[];
  };
  focus: FocusArea[];
};

const DEMOS: Record<Feature, DemoConfig> = {
  inventory: {
    screenshot: "marketing/feature-demos/source/inventory.png",
    cursor: {
      seconds: [0, 0.65, 1.05, 2.35, 2.75, 4.45, 4.9, 7],
      points: [
        { x: 72, y: 250 },
        { x: 72, y: 250 },
        { x: 995, y: 380 },
        { x: 995, y: 380 },
        { x: 1148, y: 380 },
        { x: 1148, y: 380 },
        { x: 760, y: 572 },
        { x: 760, y: 572 },
      ],
      clicks: [
        { x: 72, y: 250, at: 0.72 },
        { x: 995, y: 380, at: 2.42 },
        { x: 1148, y: 380, at: 4.55 },
      ],
    },
    focus: [
      { at: 0.35, until: 1.7, x: 12, y: 232, width: 228, height: 36, label: "进入库存" },
      { at: 2.0, until: 3.45, x: 808, y: 361, width: 206, height: 38, label: "输入商品关键字" },
      { at: 4.15, until: 6.35, x: 308, y: 442, width: 916, height: 220, label: "查看库存结果" },
    ],
  },
  procurement: {
    screenshot: "marketing/feature-demos/source/procurement.png",
    cursor: {
      seconds: [0, 0.65, 1.05, 2.25, 2.75, 4.4, 4.85, 7],
      points: [
        { x: 72, y: 288 },
        { x: 72, y: 288 },
        { x: 556, y: 126 },
        { x: 556, y: 126 },
        { x: 790, y: 352 },
        { x: 790, y: 352 },
        { x: 1215, y: 730 },
        { x: 1215, y: 730 },
      ],
      clicks: [
        { x: 72, y: 288, at: 0.72 },
        { x: 556, y: 126, at: 2.34 },
        { x: 1215, y: 730, at: 4.72 },
      ],
    },
    focus: [
      { at: 0.35, until: 1.65, x: 12, y: 270, width: 228, height: 36, label: "进入采购" },
      { at: 1.9, until: 3.15, x: 424, y: 103, width: 228, height: 44, label: "选择供应商" },
      { at: 3.35, until: 5.15, x: 268, y: 216, width: 960, height: 168, label: "补齐入库明细" },
      { at: 4.55, until: 6.45, x: 1007, y: 709, width: 258, height: 43, label: "确认入库" },
    ],
  },
  assistant: {
    screenshot: "marketing/feature-demos/source/assistant.png",
    cursor: {
      seconds: [0, 0.65, 1.05, 2.2, 2.75, 4.25, 4.8, 7],
      points: [
        { x: 72, y: 96 },
        { x: 72, y: 96 },
        { x: 744, y: 430 },
        { x: 744, y: 430 },
        { x: 676, y: 740 },
        { x: 676, y: 740 },
        { x: 1118, y: 740 },
        { x: 1118, y: 740 },
      ],
      clicks: [
        { x: 72, y: 96, at: 0.72 },
        { x: 744, y: 430, at: 2.3 },
        { x: 1118, y: 740, at: 4.92 },
      ],
    },
    focus: [
      { at: 0.35, until: 1.65, x: 12, y: 80, width: 228, height: 34, label: "打开 AI 助理" },
      { at: 1.9, until: 3.15, x: 625, y: 411, width: 302, height: 46, label: "选择查库存" },
      { at: 3.45, until: 6.45, x: 383, y: 707, width: 766, height: 64, label: "输入并发送问题" },
    ],
  },
  "vehicle-status": {
    screenshot: "marketing/feature-demos/source/vehicle-status.png",
    cursor: {
      seconds: [0, 0.65, 1.05, 2.25, 2.7, 4.2, 4.85, 7],
      points: [
        { x: 72, y: 364 },
        { x: 72, y: 364 },
        { x: 430, y: 235 },
        { x: 430, y: 235 },
        { x: 498, y: 235 },
        { x: 498, y: 235 },
        { x: 825, y: 390 },
        { x: 825, y: 390 },
      ],
      clicks: [
        { x: 72, y: 364, at: 0.72 },
        { x: 430, y: 235, at: 2.34 },
        { x: 825, y: 390, at: 4.55 },
      ],
    },
    focus: [
      { at: 0.35, until: 1.65, x: 12, y: 346, width: 228, height: 36, label: "进入车辆状态" },
      { at: 1.9, until: 3.15, x: 308, y: 217, width: 210, height: 36, label: "按车架号搜索" },
      { at: 3.45, until: 6.35, x: 308, y: 272, width: 916, height: 200, label: "查看流程进度" },
    ],
  },
  finance: {
    screenshot: "marketing/feature-demos/source/finance.png",
    cursor: {
      seconds: [0, 0.65, 1.05, 2.25, 2.75, 4.25, 4.8, 7],
      points: [
        { x: 72, y: 440 },
        { x: 72, y: 440 },
        { x: 1168, y: 118 },
        { x: 1168, y: 118 },
        { x: 1030, y: 393 },
        { x: 1030, y: 393 },
        { x: 1159, y: 443 },
        { x: 1159, y: 443 },
      ],
      clicks: [
        { x: 72, y: 440, at: 0.72 },
        { x: 1168, y: 118, at: 2.34 },
        { x: 1159, y: 443, at: 4.78 },
      ],
    },
    focus: [
      { at: 0.35, until: 1.65, x: 12, y: 422, width: 228, height: 36, label: "进入财务" },
      { at: 1.9, until: 3.15, x: 1124, y: 100, width: 100, height: 36, label: "新增收支" },
      { at: 3.35, until: 5.05, x: 974, y: 376, width: 204, height: 42, label: "筛选关联单据" },
      { at: 4.55, until: 6.45, x: 308, y: 504, width: 916, height: 226, label: "追溯流水" },
    ],
  },
};

export const FeatureDemoVideo = ({ feature }: FeatureDemoVideoProps) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const config = DEMOS[feature];
  const intro = ease(frame, fps, [0, 0.45], [0, 1]);
  const cursor = interpolatePoint(frame, fps, config.cursor.seconds, config.cursor.points);
  const cursorScale = config.cursor.clicks.reduce(
    (scale, click) => scale * clickBump(frame, fps, click.at),
    1,
  );

  return (
    <AbsoluteFill style={styles.root}>
      <div
        style={{
          ...styles.stage,
          opacity: intro,
          transform: `scale(${interpolate(intro, [0, 1], [0.988, 1])})`,
        }}
      >
        <Img src={staticFile(config.screenshot)} style={styles.screenshot} />
        <div style={styles.vignette} />
        {config.focus.map((area) => (
          <Focus key={`${area.label}-${area.at}`} area={area} />
        ))}
      </div>

      {config.cursor.clicks.map((click) => (
        <ClickRipple key={`${click.x}-${click.y}-${click.at}`} click={click} />
      ))}
      <Cursor x={cursor.x} y={cursor.y} scale={cursorScale} />
    </AbsoluteFill>
  );
};

const Focus = ({ area }: { area: FocusArea }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const opacity = ease(frame, fps, [area.at, area.at + 0.28, area.until - 0.28, area.until], [0, 1, 1, 0]);
  const lift = interpolate(opacity, [0, 1], [8, 0]);

  return (
    <div
      style={{
        ...styles.focus,
        left: area.x,
        top: area.y,
        width: area.width,
        height: area.height,
        opacity,
        transform: `translateY(${lift}px)`,
      }}
    >
      <span style={styles.focusLabel}>{area.label}</span>
    </div>
  );
};

const ClickRipple = ({ click }: { click: ClickPoint }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const progress = ease(frame, fps, [click.at, click.at + 0.36], [0, 1]);
  const active = frame / fps >= click.at && frame / fps <= click.at + 0.36;
  const opacity = active ? interpolate(progress, [0, 0.18, 1], [0, 0.5, 0]) : 0;

  return (
    <div
      style={{
        ...styles.ripple,
        left: click.x,
        top: click.y,
        opacity,
        transform: `translate(-50%, -50%) scale(${interpolate(progress, [0, 1], [0.3, 1.85])})`,
      }}
    />
  );
};

const Cursor = ({ x, y, scale }: { x: number; y: number; scale: number }) => (
  <svg
    viewBox="0 0 42 42"
    style={{
      ...styles.cursor,
      left: x,
      top: y,
      transform: `translate(-5px, -5px) scale(${scale})`,
    }}
  >
    <path d="M8 5 34 27l-12 1.8L16 39 8 5Z" fill="#111827" stroke="#fff" strokeLinejoin="round" strokeWidth="3" />
  </svg>
);

function interpolatePoint(frame: number, fps: number, seconds: number[], points: Point[]): Point {
  return {
    x: ease(
      frame,
      fps,
      seconds,
      points.map((point) => point.x),
    ),
    y: ease(
      frame,
      fps,
      seconds,
      points.map((point) => point.y),
    ),
  };
}

function ease(frame: number, fps: number, seconds: number[], values: number[]) {
  return interpolate(frame, seconds.map((second) => second * fps), values, {
    easing: Easing.bezier(0.16, 1, 0.3, 1),
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });
}

function clickBump(frame: number, fps: number, at: number) {
  return ease(frame, fps, [at, at + 0.1, at + 0.22], [1, 0.86, 1]);
}

const styles: Record<string, CSSProperties> = {
  root: {
    backgroundColor: "#f8fafc",
    color: "#111827",
    fontFamily: "Inter, ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, 'PingFang SC', sans-serif",
    overflow: "hidden",
  },
  stage: {
    position: "absolute",
    inset: 0,
    overflow: "hidden",
    backgroundColor: "#fff",
    transformOrigin: "50% 50%",
  },
  screenshot: {
    width: "100%",
    height: "100%",
    objectFit: "cover",
  },
  vignette: {
    position: "absolute",
    inset: 0,
    background:
      "linear-gradient(180deg, rgba(15,23,42,0.04) 0%, rgba(15,23,42,0) 18%, rgba(15,23,42,0.06) 100%)",
    pointerEvents: "none",
  },
  focus: {
    position: "absolute",
    borderRadius: 10,
    boxShadow:
      "0 0 0 999px rgba(15,23,42,0.06), 0 0 0 2px rgba(17,24,39,0.76), 0 18px 42px rgba(15,23,42,0.12)",
    pointerEvents: "none",
  },
  focusLabel: {
    position: "absolute",
    left: 10,
    top: -33,
    height: 26,
    display: "flex",
    alignItems: "center",
    whiteSpace: "nowrap",
    borderRadius: 999,
    padding: "0 11px",
    backgroundColor: "#111827",
    color: "#fff",
    boxShadow: "0 10px 26px rgba(15,23,42,0.18)",
    fontSize: 13,
    fontWeight: 700,
  },
  ripple: {
    position: "absolute",
    width: 42,
    height: 42,
    borderRadius: 999,
    border: "3px solid rgba(17,24,39,0.72)",
    backgroundColor: "rgba(255,255,255,0.2)",
    pointerEvents: "none",
  },
  cursor: {
    position: "absolute",
    width: 42,
    height: 42,
    filter: "drop-shadow(0 10px 14px rgba(15,23,42,0.28))",
    transformOrigin: "8px 8px",
    pointerEvents: "none",
  },
};
