import { useEffect, type ButtonHTMLAttributes, type ReactNode } from "react";
import { STATUS_LABEL } from "../lib/types";

export function Button({
  variant = "primary",
  className = "",
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: "primary" | "secondary" | "danger" | "ghost" }) {
  const styles = {
    primary: "bg-accent text-white hover:bg-[#2f49d6] disabled:opacity-50",
    secondary: "bg-white text-ink border border-line hover:bg-canvas",
    danger: "bg-bad text-white hover:bg-[#b43333]",
    ghost: "text-muted hover:bg-canvas hover:text-ink",
  }[variant];
  return (
    <button
      className={`inline-flex items-center justify-center gap-2 rounded-md px-3 py-2 text-sm font-semibold tracking-tight transition-colors disabled:cursor-not-allowed ${styles} ${className}`}
      {...props}
    />
  );
}

export function Field({ label, error, children }: { label: string; error?: string; children: ReactNode }) {
  return (
    <label className="block text-sm">
      <span className="mb-1 block font-medium text-ink">{label}</span>
      {children}
      {error ? <span className="mt-1 block text-xs text-bad">{error}</span> : null}
    </label>
  );
}

export const controlClass =
  "w-full rounded-md border border-line bg-white px-3 py-2 text-sm text-ink outline-none focus:border-accent";

export function Modal({
  open,
  title,
  children,
  onClose,
}: {
  open: boolean;
  title: string;
  children: ReactNode;
  onClose: () => void;
}) {
  useEffect(() => {
    if (!open) return;
    function onKey(event: KeyboardEvent) {
      if (event.key === "Escape") onClose();
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, onClose]);
  if (!open) return null;
  return (
    <div className="fixed inset-0 z-50 flex items-end justify-center bg-[#121a2b]/45 p-4 sm:items-center" role="presentation" onClick={onClose}>
      <div
        className="max-h-[90vh] w-full max-w-lg overflow-auto rounded-xl border border-line bg-white shadow-[0_24px_60px_rgba(18,26,43,0.18)]"
        role="dialog"
        aria-modal="true"
        aria-labelledby="dialog-title"
        onClick={(event) => event.stopPropagation()}
      >
        <div className="flex items-center justify-between border-b border-line px-5 py-4">
          <h2 id="dialog-title" className="text-base font-semibold tracking-tight">{title}</h2>
          <button className="rounded-md px-2 py-1 text-sm text-muted hover:bg-canvas" onClick={onClose} type="button">
            Close
          </button>
        </div>
        <div className="px-5 py-4">{children}</div>
      </div>
    </div>
  );
}

export function Banner({ tone = "info", children }: { tone?: "info" | "good" | "warn" | "bad"; children: ReactNode }) {
  const styles = {
    info: "border-line bg-white text-ink",
    good: "border-[#cde8db] bg-[#f3faf6] text-good",
    warn: "border-[#f3e2c2] bg-[#fdf8ef] text-[#8a5a10]",
    bad: "border-[#f3cfcf] bg-[#fdf4f4] text-bad",
  }[tone];
  return <div className={`rounded-md border px-3 py-2 text-sm ${styles}`}>{children}</div>;
}

export function StatusPill({ status }: { status: string }) {
  const label = STATUS_LABEL[status] || status;
  const styles: Record<string, string> = {
    WORKING: "bg-[#eef2ff] text-[#2f4ac4]",
    WEEKLY_OFF: "bg-[#f2f4f7] text-[#475467]",
    PUBLIC_HOLIDAY: "bg-[#fbf6ea] text-[#8a5a10]",
    CLOSED: "bg-[#f7f8fa] text-[#98a2b3]",
    LEAVE: "bg-[#fdecec] text-bad",
    COMP_OFF: "bg-[#f4f1fb] text-[#5b4b8a]",
    UNAVAILABLE: "bg-[#fdecec] text-bad",
    CONFLICT: "bg-[#fdecec] text-bad",
    UNASSIGNED: "bg-white text-[#98a2b3]",
    ACTIVE: "bg-[#f3faf6] text-good",
    INACTIVE: "bg-[#f2f4f7] text-muted",
    APPROVED: "bg-[#f3faf6] text-good",
    PENDING: "bg-[#fbf6ea] text-[#8a5a10]",
    REJECTED: "bg-[#f2f4f7] text-muted",
    CRITICAL: "bg-[#fdecec] text-bad",
    WARNING: "bg-[#fbf6ea] text-[#8a5a10]",
    INFO: "bg-[#f2f4f7] text-[#475467]",
    OPEN: "bg-[#fdecec] text-bad",
    RESOLVED: "bg-[#f3faf6] text-good",
    DRAFT: "bg-[#fbf6ea] text-[#8a5a10]",
    PUBLISHED: "bg-[#f3faf6] text-good",
  };
  return <span className={`inline-flex rounded px-2 py-0.5 text-xs font-medium ${styles[status] || "bg-canvas text-muted"}`}>{label}</span>;
}

export function Empty({ title, body }: { title: string; body: string }) {
  return (
    <div className="rounded-lg border border-dashed border-line bg-white px-6 py-12 text-center">
      <h3 className="text-base font-semibold">{title}</h3>
      <p className="mx-auto mt-2 max-w-md text-sm text-muted">{body}</p>
    </div>
  );
}

export function Loading({ label = "Loading" }: { label?: string }) {
  return (
    <div className="rounded-lg border border-line bg-white px-6 py-10 text-sm text-muted" role="status">
      {label}…
    </div>
  );
}

export function ErrorState({ message }: { message: string }) {
  return <Banner tone="bad">{message}</Banner>;
}
