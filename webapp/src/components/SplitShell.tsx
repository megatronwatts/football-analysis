import { Logo } from "./Logo";
import { ThemeToggle } from "./ThemeToggle";

/** Sign-in and box set-up layout from the designs: photo panel on the left, form on the right. */
export function SplitShell({
  title, blurb, step, steps, children,
}: {
  title: React.ReactNode;
  blurb: string;
  step?: number;
  steps?: number;
  children: React.ReactNode;
}) {
  return (
    <main className="split">
      <aside className="split-panel">
        <Logo />
        <div>
          <h1>{title}</h1>
          <p>{blurb}</p>
          {steps ? (
            <div className="dashes" role="img" aria-label={`Step ${step} of ${steps}`}>
              {Array.from({ length: steps }, (_, i) => <span key={i} className={i + 1 === step ? "on" : ""} />)}
            </div>
          ) : null}
        </div>
      </aside>
      <section className="split-form">
        <div className="split-theme"><ThemeToggle /></div>
        <div className="split-inner">{children}</div>
      </section>
    </main>
  );
}
