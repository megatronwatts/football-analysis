// The API (accounts, boxes, matches, GPU pods) is the Python app in ../site. The browser calls
// /api/* on this site and Next forwards it there, so there is no CORS setup to get wrong.
const apiOrigin = (process.env.API_ORIGIN || "http://localhost:3000").replace(/\/+$/, "");

if (process.env.VERCEL && !process.env.API_ORIGIN) {
  throw new Error("Set API_ORIGIN (the URL of the deployed site/ API) in the Vercel project settings.");
}

/** @type {import('next').NextConfig} */
const config = {
  poweredByHeader: false,
  turbopack: { root: import.meta.dirname },
  async rewrites() {
    return [{ source: "/api/:path*", destination: `${apiOrigin}/api/:path*` }];
  },
  async headers() {
    return [{
      source: "/(.*)",
      headers: [
        { key: "X-Content-Type-Options", value: "nosniff" },
        { key: "Referrer-Policy", value: "no-referrer" },
        { key: "X-Frame-Options", value: "DENY" },
      ],
    }];
  },
};

export default config;
