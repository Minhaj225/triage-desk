import { useRef } from "react";

import { gsap, prefersReducedMotion, useGSAP } from "../lib/gsap";
import { cn } from "../lib/cn";

type WordRevealProps = {
  text: string;
  className?: string;
  as?: "p" | "h2";
};

/** Editorial scroll-scrubbed copy; the static text stays in the accessibility tree. */
export function WordReveal({ text, className, as = "p" }: WordRevealProps) {
  const scope = useRef<HTMLDivElement>(null);
  const words = text.split(/\s+/);

  useGSAP(
    () => {
      if (!scope.current || prefersReducedMotion()) return;
      const targets = scope.current.querySelectorAll("[data-word]");
      gsap.fromTo(
        targets,
        { opacity: 0.16 },
        {
          opacity: 1,
          ease: "none",
          stagger: 0.08,
          scrollTrigger: {
            trigger: scope.current,
            start: "top 88%",
            end: "top 42%",
            scrub: true,
          },
        },
      );
    },
    { scope },
  );

  const Tag = as;

  return (
    <div ref={scope}>
      <Tag className={cn("display", className)} aria-label={text}>
        <span className="sr-only">{text}</span>
        <span aria-hidden="true">
          {words.map((word, index) => (
            <span key={`${word}-${index}`} data-word className="inline-block">
              {word}
              {index < words.length - 1 ? "\u00A0" : ""}
            </span>
          ))}
        </span>
      </Tag>
    </div>
  );
}
