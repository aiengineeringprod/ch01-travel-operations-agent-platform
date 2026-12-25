import { useEffect, useState } from 'react';

export function prefersReducedMotion(): boolean {
  return typeof window !== 'undefined' &&
    typeof window.matchMedia === 'function' &&
    window.matchMedia('(prefers-reduced-motion: reduce)').matches;
}

/** Counts from 0 up to `value`. Jumps straight to the value when motion is reduced. */
export function AnimatedCounter({ value, label, testId }: { value: number; label: string; testId?: string }) {
  const [shown, setShown] = useState(0);

  useEffect(() => {
    if (prefersReducedMotion() || typeof requestAnimationFrame !== 'function') {
      setShown(value);
      return;
    }
    const duration = 800;
    const start = performance.now();
    let frame = 0;
    const step = (now: number) => {
      const t = Math.min(1, (now - start) / duration);
      setShown(Math.round(value * (1 - Math.pow(1 - t, 3))));
      if (t < 1) frame = requestAnimationFrame(step);
    };
    frame = requestAnimationFrame(step);
    return () => cancelAnimationFrame(frame);
  }, [value]);

  return (
    <div className="stat-tile card">
      <div className="stat-value" data-testid={testId}>{shown.toLocaleString('en-US')}</div>
      <div className="stat-label muted">{label}</div>
    </div>
  );
}
