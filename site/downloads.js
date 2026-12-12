// Fills download buttons from the newest share-v* release of the client fork.
// Used by the GitHub Pages site (site/) and the server landing page (server/landing/);
// keep the two copies identical.
//
// GitHub's /releases/latest skips pre-releases, so this reads the release list instead.
// Markup: <a data-asset="setup|windows|appimage|targz|sums"> buttons, plus optional
// [data-release="version|date|link"] text slots and a [data-release-status] element.
(() => {
  const REPO = "Moosavim693/mumble";
  const RELEASES = `https://github.com/${REPO}/releases`;
  const PATTERNS = {
    setup: /-windows-x64-setup\.exe$/,
    windows: /-windows-x64\.zip$/,
    appimage: /\.AppImage$/,
    targz: /-linux-x86_64\.tar\.gz$/,
    sums: /^SHA256SUMS$/,
  };

  const $$ = (sel) => document.querySelectorAll(sel);
  const mb = (bytes) => `${Math.round(bytes / 1048576)} MB`;
  const setStatus = (text) => $$("[data-release-status]").forEach((el) => { el.textContent = text; el.hidden = !text; });

  // Until (or unless) the API answers, every button goes to the releases page.
  $$("a[data-asset]").forEach((a) => { a.href = RELEASES; });

  const ua = navigator.userAgent.toLowerCase();
  const os = ua.includes("windows") ? "windows" : ua.includes("linux") && !ua.includes("android") ? "linux" : null;
  if (os) $$(`[data-os="${os}"]`).forEach((el) => el.classList.add("recommended"));

  fetch(`https://api.github.com/repos/${REPO}/releases?per_page=30`, { headers: { Accept: "application/vnd.github+json" } })
    .then((res) => (res.ok ? res.json() : Promise.reject(new Error(`GitHub answered ${res.status}`))))
    .then((list) => {
      const rel = list.find((r) => !r.draft && r.tag_name.startsWith("share-v") && r.assets.length);
      if (!rel) {
        setStatus("No release yet. Check back soon.");
        return;
      }
      const version = rel.tag_name.replace(/^share-v/, "");
      const date = new Date(rel.published_at).toLocaleDateString(undefined, { year: "numeric", month: "short", day: "numeric" });
      $$('[data-release="version"]').forEach((el) => { el.textContent = version + (rel.prerelease ? " (pre-release)" : ""); });
      $$('[data-release="date"]').forEach((el) => { el.textContent = date; });
      $$('[data-release="link"]').forEach((el) => { el.href = rel.html_url; });

      for (const [key, re] of Object.entries(PATTERNS)) {
        const asset = rel.assets.find((a) => re.test(a.name));
        $$(`a[data-asset="${key}"]`).forEach((a) => {
          if (!asset) { a.href = rel.html_url; return; }
          a.href = asset.browser_download_url;
          a.title = asset.name;
          const size = a.querySelector("[data-size]");
          if (size && key !== "sums") size.textContent = mb(asset.size);
        });
      }
      setStatus("");
    })
    .catch(() => setStatus("Couldn't reach GitHub to list the files. The buttons open the releases page instead."));
})();
