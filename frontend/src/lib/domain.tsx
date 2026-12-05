// The UI never assumes a domain. Everything it calls an item, every field it shows and every
// example it builds comes from the active domain pack, served by GET /api/config.
import { createContext, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { get } from "./api";

export interface Config {
  profile: string;
  pack: string;
  item_noun: string;
  attacks: string[];
  verifier?: Record<string, unknown>;
  services?: Record<string, string | null>;
  fields?: { images?: string[]; text?: string[]; structured?: string[] };
  claims?: Record<string, string[]>;
  packs?: string[];
}
export type Stats = Record<string, number>;

/** Presentation copy for the packs that ship with TrustLens. Unknown packs still render (name only). */
export const PACK_INFO: Record<string, { label: string; blurb: string; example: string; icon: "bag" | "doc" }> = {
  shopping: { label: "Shopping", blurb: "Product listings", example: "Black leather boots", icon: "bag" },
  documents: { label: "Documents", blurb: "Papers and résumés", example: "Efficient attention for long documents", icon: "doc" },
};

export const plural = (n: string) => (/[^aeiou]y$/i.test(n) ? n.slice(0, -1) + "ies" : /(s|x|ch|sh)$/i.test(n) ? n + "es" : n + "s");
export const cap = (s: string) => (s ? s[0].toUpperCase() + s.slice(1) : s);
export const human = (k: string) => k.replace(/_/g, " ");
/** Display form of prose coming from the backend: no hyphens between words (IDs and code are left alone). */
export const prose = (s: string) =>
  cap(s.replace(/\[([^\]]*)\]/g, (_, inner: string) => inner.replace(/['"]/g, ""))   // ['colour', 'material'] -> colour, material
    .replace(/\((s|es)\)/g, "$1")                                                       // listing(s) -> listings
    .replace(/(\w)-(?=\w)/g, "$1 ").replace(/\s[–—-]\s/g, ", "));

export interface Domain {
  ready: boolean;
  cfg: Config | null;
  pack: string;
  packLabel: string;
  noun: string;
  nouns: string;
  fields: string[];
  vocab: Record<string, string[]>;
  attacks: string[];
  packs: string[];
  stats: Stats | null;
}

const Ctx = createContext<Domain | null>(null);

export function DomainProvider({ children }: { children: ReactNode }) {
  const [cfg, setCfg] = useState<Config | null>(null);
  const [ready, setReady] = useState(false);
  const [stats, setStats] = useState<Stats | null>(null);

  useEffect(() => {
    get<Config>("/config").then(setCfg).catch(() => setCfg(null)).finally(() => setReady(true));
    const tick = () => get<Stats>("/stats").then(setStats).catch(() => {});
    tick();
    const t = setInterval(tick, 5000);
    return () => clearInterval(t);
  }, []);

  const value = useMemo<Domain>(() => {
    const pack = cfg?.pack ?? "default";
    const noun = cfg?.item_noun ?? "item";
    const vocab = cfg?.claims ?? {};
    // structured fields, falling back to the claim vocabulary's attributes for older APIs
    const fields = cfg?.fields?.structured?.length ? cfg.fields.structured : Object.keys(vocab);
    return {
      ready, cfg, pack, noun, nouns: plural(noun), fields, vocab, stats,
      packLabel: PACK_INFO[pack]?.label ?? cap(pack),
      attacks: cfg?.attacks ?? [],
      packs: cfg?.packs?.length ? cfg.packs : [pack],
    };
  }, [cfg, ready, stats]);

  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function useDomain(): Domain {
  const d = useContext(Ctx);
  if (!d) throw new Error("useDomain outside DomainProvider");
  return d;
}
