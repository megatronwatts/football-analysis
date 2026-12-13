// Public URL of the API server (backend/app.py). With a Cloudflare quick tunnel this changes on every restart:
// either update it here and redeploy, or open the site once with ?api=https://new-url (it is remembered).
window.FOOTBALL_CONFIG = {
  API_URL: "http://localhost:8080",
};
