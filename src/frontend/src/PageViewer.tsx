import {
  type MouseEvent,
  type PointerEvent,
  useCallback,
  useEffect,
  useLayoutEffect,
  useRef,
  useState,
} from "react";
import type { ReviewItem } from "./types";

// How the review page got here, since each step answered something reviewers ran into:
//  1. The mock screens drew a fake page of grey lines, so nothing could be read off it.
//  2. On the real API the scan showed, but fitted into the card a logbook's digits were too
//     small to judge a strike on.
//  3. Zoom buttons that widened the image inside a scrolling box made it bigger, but moving around
//     meant two scrollbars, and each zoom step jumped away from the word being looked at.
//  4. So the page now moves like a map: zoom where the pointer is, drag to move, and let the
//     current word come to the middle on its own.

// 1 is the whole page in view; nothing smaller is useful. 10x makes a single digit of a
// 2,500 px wide scan fill the view, which is as close as a strike needs.
export const MIN_SCALE = 1;
export const MAX_SCALE = 10;
// A button or key press is one deliberate step, so it is a coarse one: three presses go 1x to
// about 3.4x. The wheel and a pinch are continuous and get their own rates below.
const STEP = 1.5;
// A hand rarely holds a pointer perfectly still through a click. Below this many pixels of
// movement a press is still a click on a box, not the start of a drag.
const DRAG_PX = 4;

interface View {
  scale: number;
  x: number;
  y: number;
}

export interface Box {
  id: string;
  bbox_frac: [number, number, number, number];
  className: string;
  title: string;
}

interface Props {
  url: string;
  alt: string;
  boxes: Box[];
  focus: ReviewItem["bbox_frac"] | null;
  onSelect: (id: string) => void;
}

const clampScale = (s: number) => Math.min(MAX_SCALE, Math.max(MIN_SCALE, s));

// A map-style view of one page: wheel or pinch zooms about the pointer, drag pans, a double
// click zooms in. Boxes ride along in the page's own coordinates, so they stay on their words.
// The page is moved with one CSS transform rather than by resizing the image: the browser
// redraws a transform on the GPU, so a pinch stays smooth on a large scan.
export default function PageViewer({ url, alt, boxes, focus, onSelect }: Props) {
  const viewport = useRef<HTMLDivElement>(null);
  const [size, setSize] = useState({ w: 0, h: 0 });
  const [aspect, setAspect] = useState(0);
  const [view, setView] = useState<View>({ scale: 1, x: 0, y: 0 });
  const drag = useRef<{ id: number; x: number; y: number; moved: boolean } | null>(null);
  const justDragged = useRef(false);

  // The page at scale 1, fitted whole inside the viewport.
  const fitW = aspect ? Math.min(size.w, size.h / aspect) : size.w;
  const fitH = fitW * aspect;

  // Without limits a fast drag or a zoom out could fling the page out of view, leaving the reviewer
  // with an empty box and no idea where the page went. Along each axis, a page smaller than the
  // view sits in its middle; a larger one can move until its edge meets the view's edge.
  const clamp = useCallback(
    (v: View): View => {
      const cw = fitW * v.scale;
      const ch = fitH * v.scale;
      const axis = (pos: number, content: number, room: number) =>
        content <= room ? (room - content) / 2 : Math.min(0, Math.max(room - content, pos));
      return { scale: v.scale, x: axis(v.x, cw, size.w), y: axis(v.y, ch, size.h) };
    },
    [fitW, fitH, size.w, size.h],
  );

  // Zooming about a point keeps whatever is under the pointer under the pointer, as a map does.
  // Zooming about the corner, the CSS default, would slide the word being studied away on
  // every step. The page point under (px, py) stays put when the offset is scaled about it.
  const zoomAt = useCallback(
    (factor: number, px: number, py: number) => {
      setView((v) => {
        const scale = clampScale(v.scale * factor);
        const k = scale / v.scale;
        return clamp({ scale, x: px - (px - v.x) * k, y: py - (py - v.y) * k });
      });
    },
    [clamp],
  );

  // The buttons and keys have no pointer position, so they zoom about the middle of the view.
  const zoomCentre = useCallback(
    (factor: number) => zoomAt(factor, size.w / 2, size.h / 2),
    [zoomAt, size.w, size.h],
  );

  useLayoutEffect(() => {
    const el = viewport.current;
    if (!el) return;
    const measure = () => setSize({ w: el.clientWidth, h: el.clientHeight });
    measure();
    if (typeof ResizeObserver === "undefined") return;
    const ro = new ResizeObserver(measure);
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  // Keep the view legal when the viewport or the page changes size.
  useEffect(() => {
    setView((v) => clamp(v));
  }, [clamp]);

  // Zoomed in, bring the current word to the middle as the reviewer moves on. A reviewer pressing
  // Y or N through a page at 300% would otherwise have to find each next box by dragging. The
  // zoom is kept, so they set it once for a page. At 1x the whole page shows, so it stays put.
  useEffect(() => {
    if (!focus) return;
    setView((v) => {
      if (v.scale <= 1) return clamp(v);
      const [x0, y0, x1, y1] = focus;
      const cx = ((x0 + x1) / 2) * fitW * v.scale;
      const cy = ((y0 + y1) / 2) * fitH * v.scale;
      return clamp({ scale: v.scale, x: size.w / 2 - cx, y: size.h / 2 - cy });
    });
  }, [focus, fitW, fitH, size.w, size.h, clamp]);

  // React's wheel listener is passive, so the page would scroll too; this one can stop it.
  useEffect(() => {
    const el = viewport.current;
    if (!el) return;
    const onWheel = (e: WheelEvent) => {
      e.preventDefault();
      const r = el.getBoundingClientRect();
      // A trackpad pinch arrives as a wheel event with ctrlKey and small deltas, so it gets a
      // faster rate to keep up with the fingers. A mouse wheel notch is about 100, so 0.0015
      // makes one notch about 16%, near Google Maps' pace. An exponential factor makes zooming
      // in and then back out by the same amount land where it started.
      const rate = e.ctrlKey ? 0.01 : 0.0015;
      zoomAt(Math.exp(-e.deltaY * rate), e.clientX - r.left, e.clientY - r.top);
    };
    el.addEventListener("wheel", onWheel, { passive: false });
    return () => el.removeEventListener("wheel", onWheel);
  }, [zoomAt]);

  // Keyboard zoom for reviewers working through the queue with Y / N, so their hands can stay
  // on the keys. "=" counts as "+" since "+" needs Shift on most keyboards. Typing in the
  // reviewer or correction boxes must not zoom.
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const tag = (e.target as HTMLElement).tagName;
      if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT") return;
      if (e.metaKey || e.ctrlKey || e.altKey) return;
      if (e.key === "+" || e.key === "=") zoomCentre(STEP);
      else if (e.key === "-") zoomCentre(1 / STEP);
      else if (e.key === "0") setView(clamp({ scale: 1, x: 0, y: 0 }));
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [zoomCentre, clamp]);

  function onPointerDown(e: PointerEvent<HTMLDivElement>) {
    if (e.button !== 0) return;
    drag.current = { id: e.pointerId, x: e.clientX, y: e.clientY, moved: false };
  }

  function onPointerMove(e: PointerEvent<HTMLDivElement>) {
    const d = drag.current;
    if (!d || d.id !== e.pointerId) return;
    const dx = e.clientX - d.x;
    const dy = e.clientY - d.y;
    if (!d.moved) {
      if (Math.hypot(dx, dy) < DRAG_PX) return;
      d.moved = true;
      // Captured only once it is a drag, so a plain click still reaches the box under it.
      e.currentTarget.setPointerCapture(e.pointerId);
    }
    d.x = e.clientX;
    d.y = e.clientY;
    setView((v) => clamp({ scale: v.scale, x: v.x + dx, y: v.y + dy }));
  }

  function onPointerUp(e: PointerEvent<HTMLDivElement>) {
    const d = drag.current;
    if (!d || d.id !== e.pointerId) return;
    justDragged.current = d.moved;
    drag.current = null;
  }

  // A double click zooms in where it lands, as on a map: the quickest way in to a word.
  function onDoubleClick(e: MouseEvent<HTMLDivElement>) {
    const r = e.currentTarget.getBoundingClientRect();
    zoomAt(2, e.clientX - r.left, e.clientY - r.top);
  }

  const { scale } = view;

  return (
    <>
      <div className="zoom-bar">
        <button
          type="button"
          className="secondary"
          aria-label="Zoom out"
          disabled={scale <= MIN_SCALE}
          onClick={() => zoomCentre(1 / STEP)}
        >
          −
        </button>
        <span className="muted-small" data-testid="zoom-level">
          {Math.round(scale * 100)}%
        </span>
        <button
          type="button"
          className="secondary"
          aria-label="Zoom in"
          disabled={scale >= MAX_SCALE}
          onClick={() => zoomCentre(STEP)}
        >
          +
        </button>
        <button
          type="button"
          className="secondary"
          disabled={scale === 1}
          onClick={() => setView(clamp({ scale: 1, x: 0, y: 0 }))}
        >
          Fit
        </button>
        <span className="muted-small">scroll or pinch to zoom · drag to move</span>
      </div>
      <div
        ref={viewport}
        className="page-viewport"
        onPointerDown={onPointerDown}
        onPointerMove={onPointerMove}
        onPointerUp={onPointerUp}
        onPointerCancel={onPointerUp}
        onDoubleClick={onDoubleClick}
        // A drag that ends over a box would otherwise also count as a click on it, and skip the
        // reviewer to a word they never meant to pick.
        onClickCapture={(e) => {
          if (justDragged.current) {
            e.stopPropagation();
            justDragged.current = false;
          }
        }}
      >
        <div
          className="page-view"
          style={{
            width: fitW || "100%",
            transform: `translate(${view.x}px, ${view.y}px) scale(${scale})`,
            // Box outlines are scaled along with the page, so a 2 px border would be 20 px wide at
            // 10x and cover the word it marks. CSS multiplies the widths by this to keep them thin.
            ["--inv" as string]: 1 / scale,
          }}
        >
          <img
            src={url}
            alt={alt}
            // Without this, a drag picks up the image as a file the browser can drop elsewhere.
            draggable={false}
            onLoad={(e) => {
              const img = e.currentTarget;
              if (img.naturalWidth) setAspect(img.naturalHeight / img.naturalWidth);
            }}
          />
          {boxes.map((b) => {
            const [x0, y0, x1, y1] = b.bbox_frac;
            return (
              <button
                type="button"
                key={b.id}
                className={b.className}
                title={b.title}
                onClick={() => onSelect(b.id)}
                // Double-clicking a box picks it; it should not also zoom.
                onDoubleClick={(e) => e.stopPropagation()}
                style={{
                  left: `${x0 * 100}%`,
                  top: `${y0 * 100}%`,
                  width: `${(x1 - x0) * 100}%`,
                  height: `${(y1 - y0) * 100}%`,
                }}
              />
            );
          })}
        </div>
      </div>
    </>
  );
}
