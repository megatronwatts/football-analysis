export const BRAND = "FastBet";
export const BOX = "FastBox";

export function Logo() {
  return (
    <span className="logo">
      <svg width="28" height="22" viewBox="0 0 28 22" aria-hidden="true">
        <path d="M0 6 28 0 14 22 11.5 13 16 7 7.5 11Z" fill="#f30c2c" />
      </svg>
      {BRAND}
    </span>
  );
}
