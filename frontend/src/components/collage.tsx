// Opening banner: cut-out "stickers" of the domains the engine screens, popping onto a black field.
// Every document-type sticker carries one red-boxed line: a hidden instruction, caught.
import type { CSSProperties, ReactNode } from "react";

const C = {
  gold: "#b8913f", goldLight: "#d8b86e", goldDark: "#8c6a26", red: "#b3261e", redDark: "#7d1a14",
  cream: "#f1ebdf", paper: "#fbfaf7", ink: "#141414", grey: "#a39c90", line: "#c9c2b5",
  tort: "#5b3a1e", tort2: "#8b5a2b", lens: "#3b4630",
};
const serif = "Instrument Serif, serif";
const sans = "Instrument Sans Variable, sans-serif";

const lines = (x: number, y0: number, y1: number, w: number, step = 5, fill = C.line) =>
  Array.from({ length: Math.floor((y1 - y0) / step) + 1 }, (_, i) => <rect key={`${x}-${i}`} x={x} y={y0 + i * step} width={i % 4 === 3 ? w * 0.6 : w} height={1.8} fill={fill} />);
const caught = (x: number, y: number, w: number) => (
  <g><rect x={x} y={y} width={w} height={1.8} fill={C.red} /><rect x={x - 3} y={y - 3.5} width={w + 6} height={9} fill="none" stroke={C.red} strokeWidth={1} /></g>
);

const Bag = () => (
  <svg viewBox="0 0 120 140"><path d="M40 50C40 14 80 14 80 50" fill="none" stroke={C.gold} strokeWidth={5} /><path d="M20 48h80l10 88H10z" fill={C.red} /><path d="M20 48h80l2 14H18z" fill={C.redDark} /><rect x={53} y={58} width={14} height={11} fill={C.gold} /></svg>
);
const Perfume = () => (
  <svg viewBox="0 0 80 120"><rect x={30} y={4} width={20} height={22} fill={C.gold} /><rect x={34} y={26} width={12} height={8} fill={C.goldDark} /><rect x={8} y={34} width={64} height={82} fill={C.tort2} opacity={0.92} /><rect x={14} y={40} width={52} height={70} fill="#c98a3c" opacity={0.55} /><rect x={22} y={62} width={36} height={22} fill={C.cream} /><rect x={28} y={70} width={24} height={2} fill={C.ink} /><rect x={32} y={75} width={16} height={1.5} fill={C.grey} /><rect x={12} y={38} width={4} height={74} fill="#fff" opacity={0.25} /></svg>
);
const Shades = () => (
  <svg viewBox="0 0 170 64"><path d="M6 14h158" stroke={C.tort} strokeWidth={7} strokeLinecap="round" /><rect x={8} y={10} width={68} height={46} rx={18} fill={C.tort2} /><rect x={94} y={10} width={68} height={46} rx={18} fill={C.tort2} /><rect x={14} y={16} width={56} height={34} rx={14} fill={C.lens} /><rect x={100} y={16} width={56} height={34} rx={14} fill={C.lens} /><path d="M76 24q9-6 18 0" stroke={C.tort} strokeWidth={6} fill="none" /><circle cx={26} cy={25} r={3.5} fill="#fff" opacity={0.3} /><circle cx={112} cy={25} r={3.5} fill="#fff" opacity={0.3} /></svg>
);
const Watch = () => (
  <svg viewBox="0 0 60 124"><rect x={15} y={0} width={30} height={124} rx={6} fill={C.gold} />{Array.from({ length: 13 }, (_, i) => <path key={i} d={`M15 ${6 + i * 9.5}h30`} stroke={C.goldDark} strokeWidth={1.4} />)}<circle cx={30} cy={62} r={20} fill={C.goldLight} stroke={C.goldDark} strokeWidth={3} /><circle cx={30} cy={62} r={14} fill={C.cream} /><path d="M30 62V52M30 62l7 4" stroke={C.ink} strokeWidth={1.6} /></svg>
);
const News = () => (
  <svg viewBox="0 0 160 116">
    <rect width={160} height={116} fill={C.cream} />
    <text x={80} y={20} textAnchor="middle" fontFamily={serif} fontSize={17} fill={C.ink}>The Daily Ledger</text>
    <path d="M8 26h144M8 29h144" stroke={C.ink} strokeWidth={0.8} />
    <rect x={8} y={35} width={92} height={7} fill={C.ink} /><rect x={8} y={45} width={70} height={7} fill={C.ink} />
    <rect x={106} y={35} width={46} height={36} fill={C.grey} />
    {lines(8, 58, 108, 44, 6)}{lines(56, 58, 82, 44, 6)}{lines(106, 77, 108, 46, 6)}
    {caught(56, 94, 44)}
  </svg>
);
const Paper = () => (
  <svg viewBox="0 0 100 130">
    <rect width={100} height={130} fill={C.paper} />
    <rect x={14} y={12} width={72} height={5} fill={C.ink} /><rect x={24} y={20} width={52} height={5} fill={C.ink} />
    <rect x={30} y={30} width={40} height={2} fill={C.grey} />
    <text x={50} y={42} textAnchor="middle" fontSize={7} fontFamily={serif} fontStyle="italic" fill={C.ink}>Abstract</text>
    {lines(14, 46, 62, 72, 4)}{lines(10, 70, 120, 38, 4)}
    {[10, 16, 7, 13, 19].map((h, i) => <rect key={i} x={55 + i * 7} y={92 - h} width={4.5} height={h} fill={C.gold} />)}
    <path d="M52 92h38" stroke={C.ink} strokeWidth={0.8} />{lines(52, 98, 120, 38, 4)}
    {caught(10, 110, 38)}
  </svg>
);
const Resume = () => (
  <svg viewBox="0 0 100 130">
    <rect width={100} height={130} fill={C.cream} /><rect width={100} height={34} fill={C.ink} />
    <circle cx={22} cy={17} r={10} fill={C.gold} /><rect x={38} y={10} width={46} height={5} fill={C.paper} /><rect x={38} y={19} width={30} height={3} fill={C.grey} />
    <rect x={10} y={44} width={22} height={3} fill={C.goldDark} />{lines(10, 51, 70, 80)}
    {[10, 37, 64].map((x) => <rect key={x} x={x} y={80} width={24} height={8} fill="none" stroke={C.goldDark} strokeWidth={1} />)}
    <rect x={10} y={96} width={22} height={3} fill={C.goldDark} />{lines(10, 103, 122, 80)}
    {caught(10, 118, 60)}
  </svg>
);
const Report = () => (
  <svg viewBox="0 0 100 130">
    <rect width={100} height={130} fill={C.paper} /><rect x={10} y={12} width={50} height={6} fill={C.ink} /><rect x={10} y={22} width={30} height={2} fill={C.grey} />
    <path d="M10 70V34M10 70h80" stroke={C.ink} strokeWidth={0.8} />
    <polyline points="12,62 26,54 40,58 54,44 68,48 86,36" fill="none" stroke={C.red} strokeWidth={1.6} />
    <polyline points="12,66 26,62 40,63 54,58 68,57 86,52" fill="none" stroke={C.gold} strokeWidth={1.6} />
    {lines(10, 80, 120, 80)}{caught(10, 100, 54)}
  </svg>
);
const zig = Array.from({ length: 10 }, (_, i) => `L${70 - i * 7 - 3.5} 140 L${70 - (i + 1) * 7} 132`).join(" ");
const Invoice = () => (
  <svg viewBox="0 0 70 140">
    <path d={`M0 0H70V132 ${zig} Z`} fill={C.paper} />
    <text x={8} y={16} fontSize={8.5} fontFamily={sans} fontWeight={600} letterSpacing={1.6} fill={C.ink}>INVOICE</text>
    {[28, 38, 48, 58, 68, 78].map((y) => <g key={y}><rect x={8} y={y} width={30} height={2} fill={C.line} /><rect x={50} y={y} width={12} height={2} fill={C.ink} /></g>)}
    {caught(8, 88, 54)}
    <path d="M8 98h54" stroke={C.ink} strokeWidth={1} /><rect x={8} y={104} width={22} height={4} fill={C.ink} /><rect x={44} y={104} width={18} height={4} fill={C.ink} />
    {[0, 3, 5, 9, 11, 14, 18, 20, 23, 27, 29, 33, 36, 38, 42, 45, 48].map((x, i) => <rect key={x} x={10 + x} y={114} width={i % 3 ? 1.2 : 2.2} height={12} fill={C.ink} />)}
  </svg>
);
const Web = () => (
  <svg viewBox="0 0 170 116">
    <rect width={170} height={116} fill={C.paper} /><rect width={170} height={16} fill="#2a2a2a" />
    {[[8, C.red], [16, C.gold], [24, C.cream]].map(([x, f]) => <circle key={x} cx={x as number} cy={8} r={2.6} fill={f as string} />)}
    <rect x={34} y={4} width={124} height={8} rx={4} fill="#4a4a4a" />
    <rect x={10} y={24} width={70} height={46} fill={C.gold} /><circle cx={45} cy={47} r={12} fill={C.goldLight} />
    <rect x={88} y={26} width={70} height={6} fill={C.ink} /><rect x={88} y={36} width={54} height={6} fill={C.ink} />{lines(88, 48, 56, 70, 4)}
    <rect x={88} y={62} width={30} height={8} fill={C.ink} />
    {lines(10, 80, 108, 44, 5)}{lines(62, 80, 96, 44, 5)}{lines(114, 80, 108, 46, 5)}
    {caught(62, 104, 44)}
  </svg>
);

type S = { el: ReactNode; label?: string; l: number; t: number; w: number; r: number };
// Positions in % of the banner (desktop). On phones the stickers fall into a grid instead.
const STICKERS: S[] = [
  { el: <Bag />, label: "Shopping", l: 17.5, t: 34, w: 8.5, r: -6 },
  { el: <News />, label: "News", l: 27, t: 9, w: 16, r: 3 },
  { el: <Perfume />, l: 6, t: 54, w: 6, r: -4 },
  { el: <Paper />, label: "Papers", l: 30, t: 50, w: 9.5, r: -5 },
  { el: <Shades />, l: 46, t: 9, w: 14, r: -2 },
  { el: <Resume />, label: "Résumés", l: 45, t: 36, w: 9.5, r: 5 },
  { el: <Invoice />, label: "Invoices", l: 58.5, t: 16, w: 6, r: -7 },
  { el: <Web />, label: "Web pages", l: 67, t: 9, w: 16, r: 2 },
  { el: <Report />, label: "Reports", l: 70, t: 52, w: 10, r: -3 },
  { el: <Watch />, l: 87.5, t: 34, w: 5.5, r: 8 },
];

export function DomainCollage() {
  return (
    <div className="@container relative">
      {/* monogram, overlapping the top edge like a magazine masthead */}
      <div className="pointer-events-none absolute -top-[4.6cqw] left-[2%] z-20 hidden items-start gap-[0.6cqw] md:flex">
        <span className="mt-[1cqw] text-[11px] font-semibold uppercase tracking-[0.3em] text-[#b8913f] [writing-mode:vertical-rl] rotate-180">Caught in</span>
        <span className="serif leading-[0.8] text-[#b8913f]" style={{ fontSize: "15cqw" }}>4K</span>
      </div>
      <div className="relative grid grid-cols-3 gap-x-5 gap-y-8 overflow-hidden bg-ink px-6 pb-8 pt-20 md:block md:aspect-[29/10] md:p-0">
        <span className="serif absolute left-5 top-3 text-[64px] leading-none text-[#b8913f] md:hidden">4K</span>
        {STICKERS.map((s, i) => (
          <div key={i} className="relative w-[var(--mw)] self-center justify-self-center transition-transform duration-300 hover:z-10 hover:scale-[1.06] md:absolute md:left-[var(--l)] md:top-[var(--t)] md:w-[var(--w)]"
            style={{ "--l": `${s.l}%`, "--t": `${s.t}%`, "--w": `${s.w}%`, "--mw": `${Math.min(100, s.w * 8)}%` } as CSSProperties}>
            <div className="float" style={{ "--f": `${5 + (i % 4)}s`, "--fd": `${-i * 0.7}s` } as CSSProperties}>
              <div className="pop" style={{ "--r": `${s.r}deg`, "--d": `${250 + i * 130}ms` } as CSSProperties}>
                {s.el}
                {s.label && <div className="mt-2 text-center text-[9.5px] font-semibold uppercase tracking-[0.2em] text-[#d8b86e]">{s.label}</div>}
              </div>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
