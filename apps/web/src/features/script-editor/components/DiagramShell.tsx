import type { ReactNode } from "react";

export function DiagramShell({
  label,
  title,
  description,
  actions,
  children,
  status,
  className = "",
}: {
  label: string;
  title: ReactNode;
  description: ReactNode;
  actions?: ReactNode;
  children: ReactNode;
  status?: ReactNode;
  className?: string;
}) {
  return (
    <section className={`block-canvas ${className}`.trim()} aria-label={label}>
      <header className="block-canvas__toolbar">
        <div>
          <h2>{title}</h2>
          <p className="muted small">{description}</p>
        </div>
        {actions && <div className="row">{actions}</div>}
      </header>
      {children}
      {status && <div className="block-canvas__status">{status}</div>}
    </section>
  );
}
