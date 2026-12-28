// Short-Form Studio pieces for Remotion scenes: the house motion (blurs into focus as it rises, easy ease) and the short's data.
import React from "react";
import { Easing, interpolate, interpolateColors, useCurrentFrame, useVideoConfig } from "remotion";
import data from "./data.json";

export { data };
export const EASE = Easing.bezier(0.6, 0, 0.4, 1);
const norm = (s: string) => s.toLowerCase().replace(/[^a-z0-9$%' ]/g, "").trim();

/** Second at which a phrase is spoken in this short. Throws when it isn't there, so a typo never ships. */
export const said = (phrase: string, after = 0): number => {
  const want = norm(phrase).split(/\s+/);
  const w = data.words;
  for (let i = 0; i + want.length <= w.length; i++)
    if (w[i].start >= after - 0.01 && want.every((x, k) => norm(w[i + k].word) === x)) return w[i].start;
  throw new Error(`"${phrase}" is not spoken in this short`);
};

/** Now, in seconds. */
export const useNow = () => useCurrentFrame() / useVideoConfig().fps;

/** Eased 0 -> 1 between two seconds. */
export const useProgress = (from: number, to: number) =>
  interpolate(useNow(), [from, to], [0, 1], { easing: EASE, extrapolateLeft: "clamp", extrapolateRight: "clamp" });

/** Everything enters like this: starts just before `at` so it has settled when the word lands. */
export const Rise: React.FC<{ at: number; out?: number; dy?: number; blur?: number; style?: React.CSSProperties; children?: React.ReactNode }> =
  ({ at, out = 1e6, dy = 34, blur = 12, style, children }) => {
    const t = useNow();
    const p = useProgress(at - 0.3, at + 0.15), q = useProgress(out - 0.38, out);
    if (t < at - 0.31 || t > out) return null;
    return (
      <div style={{ ...style, opacity: Math.min(1, p * 1.6) * (1 - q), filter: `blur(${(1 - p) ** 0.8 * blur + q * 10}px)`,
        transform: `translateY(${dy * (1 - p) - 40 * q}px) scale(${0.94 + 0.06 * p - 0.03 * q})` }}>{children}</div>
    );
  };

/** The free area of the picture: clear of the head, the captions and the app buttons. Put every scene inside one. */
export const Area: React.FC<{ children?: React.ReactNode }> = ({ children }) => (
  <div style={{ position: "absolute", left: data.area.left, top: data.area.top, width: data.area.width, height: data.area.height,
    fontFamily: data.theme.font, color: data.theme.ink }}>{children}</div>
);

/** The card every UI piece sits on. */
export const Panel: React.FC<{ at: number; out?: number; style?: React.CSSProperties; children?: React.ReactNode }> = ({ at, out, style, children }) => (
  <Rise at={at} out={out} dy={90} blur={18} style={{ position: "absolute", inset: "0 0 auto 0", background: data.theme.card, borderRadius: 36,
    padding: "32px 40px", boxShadow: "0 28px 70px -14px rgba(10,10,20,.38)", ...style }}>{children}</Rise>
);

/** A line inside a Panel: the panel opens up smoothly as the line lands, so it never jumps. */
export const Line: React.FC<{ at: number; style?: React.CSSProperties; children?: React.ReactNode }> = ({ at, style, children }) => (
  <div style={{ display: "grid", gridTemplateRows: `${useProgress(at - 0.4, at + 0.05)}fr` }}>
    <div style={{ minHeight: 0 }}><Rise at={at} style={{ fontSize: 46, fontWeight: 700, letterSpacing: "-.025em", paddingTop: 14, ...style }}>{children}</Rise></div>
  </div>
);

/** The small accent label at the top of a Panel. */
export const Label: React.FC<{ children?: React.ReactNode }> = ({ children }) => (
  <div style={{ fontSize: 28, fontWeight: 650, letterSpacing: ".08em", textTransform: "uppercase", color: data.theme.label }}>{children}</div>
);

/** A phone switch that flips at `at`. */
export const Switch: React.FC<{ at: number; to?: "on" | "off" }> = ({ at, to = "off" }) => {
  const p = useProgress(at - 0.2, at + 0.2), on = to === "on" ? p : 1 - p;
  return (
    <div style={{ width: 124, height: 70, borderRadius: 35, padding: 6, background: interpolateColors(on, [0, 1], ["#C9CAD1", data.theme.accent]) }}>
      <div style={{ width: 58, height: 58, borderRadius: 29, background: "#fff", boxShadow: "0 3px 8px rgba(0,0,0,.25)", transform: `translateX(${54 * on}px)` }} />
    </div>
  );
};

/** An SVG path that draws itself between two seconds (a chart line, an arrow, an underline). Use inside <svg>. */
export const Draw: React.FC<{ d: string; from: number; to: number; color?: string; width?: number }> = ({ d, from, to, color = data.theme.accent, width = 10 }) => {
  const p = useProgress(from, to);
  return p > 0 ? <path d={d} fill="none" stroke={color} strokeWidth={width} strokeLinecap="round" strokeLinejoin="round" pathLength={1}
    strokeDasharray={1} strokeDashoffset={1 - p} /> : null;
};

/** A checkbox that fills and ticks itself at `at`. */
export const Check: React.FC<{ at: number }> = ({ at }) => {
  const p = useProgress(at - 0.15, at + 0.3), c = (a: string) => interpolateColors(p, [0, 1], [a, data.theme.accent]);
  return (
    <svg width={52} height={52} viewBox="0 0 52 52" style={{ flex: "none" }}>
      <rect x={3} y={3} width={46} height={46} rx={14} fill={c(data.theme.card)} stroke={c("#C9CAD1")} strokeWidth={4} />
      <Draw d="M15 27 L23 35 L38 18" from={at - 0.05} to={at + 0.3} color="#fff" width={6} />
    </svg>
  );
};
