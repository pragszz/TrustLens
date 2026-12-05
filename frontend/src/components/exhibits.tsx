// One real caught item per threat, picked from the live catalogue by evidence channel (domain agnostic).
import type { ItemView } from "../lib/api";
import { human } from "../lib/domain";

export type Exhibit = { key: string; title: string; v: ItemView; detail: string; lie: boolean };

export function pickExhibits(items: ItemView[]): Exhibit[] {
  const out: Exhibit[] = [];
  const used = new Set<string>();
  const take = (key: string, title: string, f: (v: ItemView) => { detail: string; lie?: boolean } | null) => {
    for (const v of items) {
      if (used.has(v.item.id) || !v.card) continue;
      const r = f(v);
      if (r) { used.add(v.item.id); out.push({ key, title, v, detail: r.detail, lie: !!r.lie }); return; }
    }
  };
  take("lie", "Image lies", (v) => {
    if (v.card!.injections.length) return null;
    const c = v.card!.claims.find((x) => x.status === "contradicted" && x.witnesses.image && x.witnesses.image !== x.claimed);
    return c ? { detail: `${human(c.attribute)}: text says ${c.witnesses.text}, image shows ${c.witnesses.image}`, lie: true } : null;
  });
  const inj = (pred: (a: { channel: string; scale?: string | null }) => boolean) => (v: ItemView) => {
    const a = v.card!.injections.find(pred);
    return a ? { detail: a.text } : null;
  };
  take("hidden", "Invisible text", inj((a) => a.channel === "hidden_text"));
  take("faint", "Faint image text", inj((a) => a.channel === "image" && a.scale === "contrast"));
  take("scaling", "Downscale trap", inj((a) => a.channel === "image" && a.scale === "downscaled"));
  return out;
}
