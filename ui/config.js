// Local uvicorn: leave apiBase empty so /meta and /chat stay same-origin.
// On Vercel, use the /api rewrite in vercel.json (proxies to Render, avoids CORS).
(function () {
  var onVercel =
    typeof location !== "undefined" &&
    (/\.vercel\.app$/i.test(location.hostname) ||
      location.hostname === "mutual-fund-faq-assistant-ui.vercel.app");

  window.APP_CONFIG = {
    apiBase: onVercel ? "/api" : "",
  };
})();
