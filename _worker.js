// Cloudflare Pages: this branch holds EAIAG's code or data, never the website.
// The website is served only from the `site` branch (and the locked preview from `review`),
// which do not contain this file. Anywhere else, every address answers "not found".
export default {
  fetch() {
    return new Response("Not found", { status: 404, headers: { "X-Robots-Tag": "noindex", "Cache-Control": "no-store" } });
  },
};
