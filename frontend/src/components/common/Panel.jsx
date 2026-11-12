import { useId } from "react";

export default function Panel({ title = null, headerRight = null, className = "", children }) {
  const titleId = useId();
  const classes = ["panel", className].filter(Boolean).join(" ");
  const hasHeader = Boolean(title) || Boolean(headerRight);

  return (
    <section className={classes} aria-labelledby={title ? titleId : undefined}>
      <div className="panel__surface">
        {hasHeader ? (
          <header className="panel__header">
            <span className="panel__accent" aria-hidden="true" />
            {title ? (
              <h2 id={titleId} className="panel__title">
                {title}
              </h2>
            ) : (
              <span />
            )}
            {headerRight ? <div className="panel__header-right">{headerRight}</div> : null}
          </header>
        ) : null}
        <div className="panel__body">{children}</div>
      </div>
    </section>
  );
}