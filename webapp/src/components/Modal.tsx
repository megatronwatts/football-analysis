"use client";

import { useEffect, useRef } from "react";
import { Icon } from "./Icon";

/** The pop-ups from the designs. A native <dialog>: Escape closes it and focus stays inside. */
export function Modal({
  title, onClose, children, dismissible = true,
}: {
  title: string;
  onClose: () => void;
  children: React.ReactNode;
  /** false while something is in progress that the user should not dismiss by accident */
  dismissible?: boolean;
}) {
  const ref = useRef<HTMLDialogElement>(null);

  useEffect(() => {
    const d = ref.current;
    if (d && !d.open) d.showModal();
    return () => d?.close();
  }, []);

  return (
    <dialog
      ref={ref}
      className="modal"
      aria-labelledby="modal-title"
      onCancel={(e) => { e.preventDefault(); if (dismissible) onClose(); }}
      onClick={(e) => { if (dismissible && e.target === ref.current) onClose(); }}
    >
      <div className="modal-head">
        <h2 id="modal-title">{title}</h2>
        {dismissible && <button type="button" className="modal-x" onClick={onClose} aria-label="Close"><Icon name="close" size={14} /></button>}
      </div>
      <div className="modal-body">{children}</div>
    </dialog>
  );
}
