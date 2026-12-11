(() => {
  const $ = (id) => document.getElementById(id);
  const step1 = $("step1"), step2 = $("step2"), err = $("err");
  const nameInput = $("username"), codeInput = $("code");

  nameInput.value = localStorage.getItem("mumbleName") || "";

  const post = async (path, body) => {
    const res = await fetch(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(typeof data.detail === "string" ? data.detail : `Request failed (${res.status})`);
    return data;
  };

  const sendCode = async () => {
    err.textContent = "";
    $("send").disabled = true;
    try {
      const username = nameInput.value.trim();
      await post("/api/web/challenge", { username });
      try { localStorage.setItem("mumbleName", username); } catch (_) {}
      step1.hidden = true;
      step2.hidden = false;
      codeInput.focus();
    } catch (e) {
      err.textContent = e.message;
    } finally {
      $("send").disabled = false;
    }
  };

  step1.addEventListener("submit", (e) => { e.preventDefault(); sendCode(); });
  $("again").addEventListener("click", (e) => { e.preventDefault(); step2.hidden = true; step1.hidden = false; });

  step2.addEventListener("submit", async (e) => {
    e.preventDefault();
    err.textContent = "";
    $("enter").disabled = true;
    try {
      const t = await post("/api/web/token", { username: nameInput.value.trim(), code: codeInput.value.trim() });
      const hash = new URLSearchParams({ mode: "view", url: t.url, token: t.token, name: t.name });
      location.href = `/share/#${hash.toString()}`;
    } catch (e) {
      err.textContent = e.message;
      $("enter").disabled = false;
    }
  });
})();
