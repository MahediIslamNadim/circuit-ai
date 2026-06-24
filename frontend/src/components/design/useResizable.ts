// Circuit AI — tiny pointer-drag resize hook for dockable panels. No deps.
// Returns the current size plus an onHandleDown to attach to a splitter handle.

import { useState, useCallback, useRef } from 'react';

type Axis = 'x' | 'y';

export function useResizable(
  initial: number,
  opts?: { axis?: Axis; min?: number; max?: number; invert?: boolean },
) {
  const { axis = 'x', min = 120, max = 900, invert = false } = opts || {};
  const [size, setSize] = useState(initial);
  const start = useRef({ pos: 0, size: 0, active: false });

  const onHandleDown = useCallback((e: React.MouseEvent) => {
    e.preventDefault();
    e.stopPropagation();
    start.current = { pos: axis === 'x' ? e.clientX : e.clientY, size, active: true };
    const onMove = (ev: MouseEvent) => {
      if (!start.current.active) return;
      const cur = axis === 'x' ? ev.clientX : ev.clientY;
      let d = cur - start.current.pos;
      if (invert) d = -d;
      setSize(Math.max(min, Math.min(max, start.current.size + d)));
    };
    const onUp = () => {
      start.current.active = false;
      window.removeEventListener('mousemove', onMove);
      window.removeEventListener('mouseup', onUp);
    };
    window.addEventListener('mousemove', onMove);
    window.addEventListener('mouseup', onUp);
  }, [axis, size, min, max, invert]);

  return { size, setSize, onHandleDown };
}
