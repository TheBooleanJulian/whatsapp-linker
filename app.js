const API = "/api/links";

const authScreen = document.getElementById("authScreen");
const appScreen = document.getElementById("appScreen");
const tabLogin = document.getElementById("tabLogin");
const tabSignup = document.getElementById("tabSignup");
const loginForm = document.getElementById("loginForm");
const signupForm = document.getElementById("signupForm");
const loginError = document.getElementById("loginError");
const signupError = document.getElementById("signupError");
const userEmail = document.getElementById("userEmail");
const logoutBtn = document.getElementById("logoutBtn");

function showAuthTab(tab) {
  const isLogin = tab === "login";
  tabLogin.classList.toggle("active", isLogin);
  tabSignup.classList.toggle("active", !isLogin);
  loginForm.classList.toggle("hidden", !isLogin);
  signupForm.classList.toggle("hidden", isLogin);
}
tabLogin.addEventListener("click", () => showAuthTab("login"));
tabSignup.addEventListener("click", () => showAuthTab("signup"));

async function checkAuth() {
  const res = await fetch("/api/auth/me");
  if (res.ok) {
    const user = await res.json();
    authScreen.classList.add("hidden");
    appScreen.classList.remove("hidden");
    userEmail.textContent = user.email;
    loadLinks();
  } else {
    appScreen.classList.add("hidden");
    authScreen.classList.remove("hidden");
  }
}

loginForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  loginError.classList.add("hidden");
  const email = document.getElementById("loginEmail").value.trim();
  const password = document.getElementById("loginPassword").value;
  const res = await fetch("/api/auth/login", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email, password }),
  });
  if (res.ok) {
    checkAuth();
  } else {
    const err = await res.json();
    loginError.textContent = err.detail || "Login failed";
    loginError.classList.remove("hidden");
  }
});

signupForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  signupError.classList.add("hidden");
  const email = document.getElementById("signupEmail").value.trim();
  const password = document.getElementById("signupPassword").value;
  const res = await fetch("/api/auth/signup", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email, password }),
  });
  if (res.ok) {
    checkAuth();
  } else {
    const err = await res.json();
    const detail = Array.isArray(err.detail)
      ? err.detail.map((d) => d.msg).join(", ")
      : err.detail;
    signupError.textContent = detail || "Signup failed";
    signupError.classList.remove("hidden");
  }
});

logoutBtn.addEventListener("click", async () => {
  await fetch("/api/auth/logout", { method: "POST" });
  checkAuth();
});

const linkGrid = document.getElementById("linkGrid");
const emptyState = document.getElementById("emptyState");
const modalOverlay = document.getElementById("modalOverlay");
const modalTitle = document.getElementById("modalTitle");
const linkForm = document.getElementById("linkForm");
const editCode = document.getElementById("editCode");
const fieldLabel = document.getElementById("fieldLabel");
const fieldPhone = document.getElementById("fieldPhone");
const fieldMessage = document.getElementById("fieldMessage");
const fieldCode = document.getElementById("fieldCode");
const customCodeField = document.getElementById("customCodeField");
const toast = document.getElementById("toast");

function showToast(msg) {
  toast.textContent = msg;
  toast.classList.remove("hidden");
  setTimeout(() => toast.classList.add("hidden"), 2200);
}

function openModal(mode, link = null) {
  linkForm.reset();
  if (mode === "create") {
    modalTitle.textContent = "New Link";
    editCode.value = "";
    customCodeField.classList.remove("hidden");
  } else {
    modalTitle.textContent = "Edit Link";
    editCode.value = link.code;
    fieldLabel.value = link.label;
    fieldPhone.value = link.phone;
    fieldMessage.value = link.message;
    // short code can't change after creation — keep it visible read-only via URL row instead
    customCodeField.classList.add("hidden");
  }
  modalOverlay.classList.remove("hidden");
}

function closeModal() {
  modalOverlay.classList.add("hidden");
}

document.getElementById("newLinkBtn").addEventListener("click", () => openModal("create"));
document.getElementById("modalClose").addEventListener("click", closeModal);
document.getElementById("cancelBtn").addEventListener("click", closeModal);
modalOverlay.addEventListener("click", (e) => { if (e.target === modalOverlay) closeModal(); });

function escapeHtml(str) {
  const div = document.createElement("div");
  div.textContent = str;
  return div.innerHTML;
}

function renderLinks(links) {
  linkGrid.innerHTML = "";
  if (links.length === 0) {
    emptyState.classList.remove("hidden");
    return;
  }
  emptyState.classList.add("hidden");

  for (const link of links) {
    const card = document.createElement("div");
    card.className = "link-card";
    card.innerHTML = `
      <div class="link-card-top">
        <div>
          <p class="link-label">${escapeHtml(link.label || "Untitled link")}</p>
          <p class="link-phone">+${escapeHtml(link.phone)}</p>
        </div>
        <span class="clicks-badge">${link.clicks} click${link.clicks === 1 ? "" : "s"}</span>
      </div>
      <div class="link-message">${escapeHtml(link.message || "(no message set)")}</div>
      <div class="short-url-row">
        <input type="text" readonly value="${link.short_url}" />
        <button class="btn btn-sm btn-ghost copy-url-btn">Copy</button>
      </div>
      <div class="card-actions">
        <button class="btn btn-sm btn-ghost edit-btn">Edit</button>
        <button class="btn btn-sm btn-ghost embed-btn">Copy embed</button>
        <button class="btn btn-sm btn-ghost delete-btn" style="color:#F5504A;">Delete</button>
      </div>
    `;

    card.querySelector(".copy-url-btn").addEventListener("click", () => {
      navigator.clipboard.writeText(link.short_url);
      showToast("Short URL copied");
    });

    card.querySelector(".embed-btn").addEventListener("click", () => {
      const snippet = `<a href="${link.short_url}" target="_blank" rel="noopener" class="cta-whatsapp">Chat on WhatsApp</a>`;
      navigator.clipboard.writeText(snippet);
      showToast("Embed HTML copied");
    });

    card.querySelector(".edit-btn").addEventListener("click", () => openModal("edit", link));

    card.querySelector(".delete-btn").addEventListener("click", async () => {
      if (!confirm(`Delete link "${link.label || link.code}"? This can't be undone.`)) return;
      await fetch(`${API}/${link.code}`, { method: "DELETE" });
      showToast("Link deleted");
      loadLinks();
    });

    linkGrid.appendChild(card);
  }
}

async function loadLinks() {
  const res = await fetch(API);
  if (res.status === 401) {
    checkAuth();
    return;
  }
  const links = await res.json();
  renderLinks(links);
}

linkForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  const code = editCode.value;
  const payload = {
    label: fieldLabel.value.trim(),
    phone: fieldPhone.value.trim(),
    message: fieldMessage.value,
  };

  try {
    let res;
    if (code) {
      res = await fetch(`${API}/${code}`, {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
    } else {
      if (fieldCode.value.trim()) payload.custom_code = fieldCode.value.trim();
      res = await fetch(API, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
    }
    if (!res.ok) {
      const err = await res.json();
      throw new Error(err.detail || "Something went wrong");
    }
    closeModal();
    showToast(code ? "Link updated" : "Link created");
    loadLinks();
  } catch (err) {
    showToast(err.message);
  }
});

checkAuth();
