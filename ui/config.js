// Local: leave apiBase empty so /meta and /chat hit the same origin as FastAPI.
// Production (Vercel): set apiBase to the Render URL, e.g. "https://mutual-fund-faq-api.onrender.com"
window.APP_CONFIG = {
  apiBase: "",
};
