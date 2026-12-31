/** How many seconds one blink takes. */
const BLINK = 0.2;

/** From the seconds since the last blink and the interval until the next one, returns how far the eyelids are closed (0 to 1). */
export function nextBlink(elapsed: number, gap: number) {
  const t = (elapsed - gap) / BLINK;
  return {
    weight: t <= 0 || t >= 1 ? 0 : Math.sin(Math.PI * t),
    done: t >= 1,
  };
}
