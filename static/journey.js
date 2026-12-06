document.querySelectorAll(".password-toggle").forEach((button) => {
  const input = document.getElementById(button.getAttribute("aria-controls"));
  if (!input) return;
  const label = button.getAttribute("aria-label").replace(/^Show /, "");
  button.hidden = false;
  button.addEventListener("click", () => {
    const show = input.type === "password";
    input.type = show ? "text" : "password";
    button.setAttribute("aria-pressed", String(show));
    button.setAttribute("aria-label", (show ? "Hide " : "Show ") + label);
    button.querySelector("span").textContent = show ? "Hide" : "Show";
  });
});

// The marker is tab-local, short-lived and contains only a transition name and time.
const transitionKey = "matchatrail-passport-motion";
function storeTransition(name) {
  try {
    if (name) sessionStorage.setItem(transitionKey, JSON.stringify({name, time: Date.now()}));
    else sessionStorage.removeItem(transitionKey);
  } catch {
    // Animation is optional when browser storage is blocked.
  }
}
function readTransition() {
  try {
    const stored = JSON.parse(sessionStorage.getItem(transitionKey));
    storeTransition(null);
    return stored && Date.now() - stored.time < 120000 ? stored.name : null;
  } catch {
    return null;
  }
}

const marker = readTransition();
const body = document.body;
const book = document.querySelector(".open-book");
const cover = document.querySelector(".closed-passport");
if (!window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
  if (marker === "open" && book && body.hasAttribute("data-passport-interior")) {
    const turn = book.querySelector(".turn-cover");
    book.classList.add("is-opening");
    turn.addEventListener("animationend", (event) => {
      if (event.target === turn) book.classList.remove("is-opening");
    });
  } else if (marker === "close" && cover && body.hasAttribute("data-passport-login")) {
    cover.classList.add("is-closing");
    cover.querySelector(".cover-surface").addEventListener("animationend", () => cover.classList.remove("is-closing"), {once: true});
  } else if (book && (marker === "next" || marker === "previous")) {
    const name = marker === "next" ? "is-turning-forward" : "is-turning-back";
    book.classList.add(name);
    book.addEventListener("animationend", (event) => {
      if (event.animationName === "spread-forward" || event.animationName === "spread-back") {
        book.classList.remove(name);
      }
    });
  }
}

document.addEventListener("click", (event) => {
  if (event.button !== 0 || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
  const link = event.target.closest("a[data-spread-turn]");
  if (link) queueMicrotask(() => {
    if (!event.defaultPrevented) storeTransition(link.dataset.spreadTurn);
  });
});

const loading = document.querySelector("[data-loading]");
const announcement = document.querySelector("[data-loading-announcement]");
let timer;
function resetLoading() {
  window.clearTimeout(timer);
  if (loading && announcement) {
    loading.hidden = true;
    announcement.textContent = "";
  }
}
document.addEventListener("submit", (event) => {
  const form = event.target;
  if (form.target || event.submitter?.formTarget) return;
  queueMicrotask(() => {
    if (event.defaultPrevented) return;
    if (form.dataset.transition) storeTransition(form.dataset.transition);
    if (form.matches("[data-pending]") && loading && announcement) {
      resetLoading();
      loading.hidden = false;
      announcement.textContent = "Whisking up something good...";
      timer = window.setTimeout(resetLoading, 10000);
    }
  });
});
window.addEventListener("pagehide", resetLoading);
window.addEventListener("pageshow", (event) => {
  resetLoading();
  if (event.persisted) {
    storeTransition(null);
    book?.classList.remove("is-opening", "is-turning-forward", "is-turning-back");
    cover?.classList.remove("is-closing");
  }
});
