"use client";

export function ThemeToggle() {
  const flip = () => {
    const root = document.documentElement;
    const next = root.dataset.theme === "light" ? "dark" : "light";
    root.dataset.theme = next;
    localStorage.setItem("fb_theme", next);
  };
  return (
    <button type="button" className="icon-btn theme-toggle" onClick={flip} aria-label="Switch light or dark">
      <span className="sun" aria-hidden="true">☀</span>
      <span className="moon" aria-hidden="true">☾</span>
    </button>
  );
}
