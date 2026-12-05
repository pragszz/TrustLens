// Minimal stroke icons (24px grid, 1.5 stroke) so diagrams can speak instead of paragraphs.
import type { ReactNode } from "react";

const P: Record<string, ReactNode> = {
  item: <><path d="M3 12.5 11.5 4H20v8.5L11.5 21z" /><circle cx="15.5" cy="8.5" r="1.4" /></>,
  scan: <><path d="M4 8V4h4M16 4h4v4M20 16v4h-4M8 20H4v-4" /><path d="M4 12h16" /></>,
  agent: <><rect x="5" y="8" width="14" height="11" /><path d="M12 8V4M9 13h.01M15 13h.01M9.5 16.5h5" /></>,
  card: <><rect x="3.5" y="5" width="17" height="14" /><path d="M7 10h6M7 14h10" /><path d="m15.5 9 1.2 1.2L19 8" /></>,
  search: <><circle cx="10.5" cy="10.5" r="6" /><path d="m15 15 5 5" /></>,
  chat: <><path d="M4 5h16v11H9l-5 4z" /><path d="M8 9.5h8M8 12.5h5" /></>,
  bag: <><path d="M5 8h14l-1 12H6z" /><path d="M9 8V6.5a3 3 0 0 1 6 0V8" /></>,
  doc: <><path d="M6 3h8l4 4v14H6z" /><path d="M14 3v4h4M9 12h6M9 15.5h6" /></>,
  plus: <><path d="M12 5v14M5 12h14" /></>,
  loop: <><path d="M20 12a8 8 0 1 1-2.3-5.6" /><path d="M20 4v4h-4" /></>,
  eye: <><path d="M2.5 12S6 5.5 12 5.5 21.5 12 21.5 12 18 18.5 12 18.5 2.5 12 2.5 12z" /><circle cx="12" cy="12" r="2.8" /></>,
  image: <><rect x="3.5" y="4.5" width="17" height="15" /><path d="m3.5 16 5-5 4 4 3-3 5 5" /><circle cx="15.5" cy="8.5" r="1.3" /></>,
  text: <><path d="M5 6h14M12 6v13M9 19h6" /></>,
  table: <><rect x="3.5" y="5" width="17" height="14" /><path d="M3.5 10h17M3.5 14.5h17M10 10v9" /></>,
  human: <><circle cx="12" cy="8" r="3.5" /><path d="M5 20c.8-3.8 3.6-6 7-6s6.2 2.2 7 6" /></>,
  shield: <><path d="M12 3 4.5 6v5.5c0 4.6 3.2 8 7.5 9.5 4.3-1.5 7.5-4.9 7.5-9.5V6z" /><path d="m8.8 12 2.2 2.2 4.4-4.6" /></>,
};

export type IconName = keyof typeof P;

export function Icon({ name, className = "size-6" }: { name: IconName | string; className?: string }) {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={1.5} strokeLinecap="square" className={className} aria-hidden>
      {P[name]}
    </svg>
  );
}
