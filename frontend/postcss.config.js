// ─── In plain words ────────────────────────────────────────────────────────────────────────────
// WHAT: PostCSS set-up needed by Tailwind.
// WHY: Build tooling only.
// WORKS WITH: tailwind.config.js.
// ───────────────────────────────────────────────────────────────────────────────────────────────
module.exports = {
  plugins: {
    tailwindcss: {},
    autoprefixer: {},
  },
}
