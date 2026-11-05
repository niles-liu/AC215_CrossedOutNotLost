import Lenis from "lenis";
import { cancelFrame, frame } from "motion/react";
import { useEffect, useRef } from "react";
import { scroll as tokens } from "./tokens";

export function useLenis(): React.MutableRefObject<Lenis | null> {
  const ref = useRef<Lenis | null>(null);
  useEffect(() => {
    const lenis = new Lenis({
      autoRaf: false,
      lerp: tokens.lerp,
      wheelMultiplier: tokens.wheelMultiplier,
    });
    ref.current = lenis;
    const tick = (data: { timestamp: number }) => lenis.raf(data.timestamp);
    frame.setup(tick, true);
    return () => {
      cancelFrame(tick);
      lenis.destroy();
      ref.current = null;
    };
  }, []);
  return ref;
}
