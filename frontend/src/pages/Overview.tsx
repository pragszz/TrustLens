import { Link } from "react-router-dom";
import { useDomain } from "../lib/domain";
import { DomainCollage } from "../components/collage";

// The banner keeps its 29:10 shape; its width is capped by the screen height so the slide never scrolls.
const FIT = { maxWidth: "calc((100dvh - 400px) * 2.9)" };

export default function OverviewPage() {
  const { noun } = useDomain();
  const a = noun === "item" ? "an item" : `a ${noun}`;
  return (
    <div className="flex flex-col lg:h-full lg:justify-center">
      <div className="mx-auto w-full" style={FIT}>
        <div className="md:pt-[4.6%]"><DomainCollage /></div>
        <div className="mt-[clamp(20px,3.5vh,40px)] grid grid-cols-1 gap-5 lg:grid-cols-[1.05fr_1fr] lg:gap-14">
          <h1 className="serif text-[40px] leading-[1.02] md:text-[clamp(40px,6.4vh,64px)]">Every {noun} checked before an AI reads it</h1>
          <div>
            <p className="serif text-[19px] leading-snug text-ink-2 md:text-[clamp(18px,2.4vh,23px)]">
              A trust layer for AI. Each {noun}'s image, text and fields are checked against each other, and instructions hidden from people are caught before a model reads them.
              <span className="text-ink"> Shopping and documents today; news and the open web next.</span>
            </p>
            <div className="mt-4 flex gap-7 text-[14px]">
              <Link to="/inspect" className="underline underline-offset-[5px] hover:text-ink-2">Inspect {a}</Link>
              <Link to="/catalogue" className="underline underline-offset-[5px] hover:text-ink-2">See what was caught</Link>
              <Link to="/redteam" className="underline underline-offset-[5px] hover:text-ink-2">Try to fool it</Link>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
