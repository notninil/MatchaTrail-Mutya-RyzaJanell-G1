(() => {
  const root = document.documentElement;
  const dark = window.matchMedia("(prefers-color-scheme: dark)");
  const reduced = window.matchMedia("(prefers-reduced-motion: reduce)");
  const themeKey = "matchatrail-desk-theme";
  const motionKey = "matchatrail-desk-motion";
  const colorKey = "matchatrail-passport-color";
  const defaultColor = "matcha";
  const colors = new Set([defaultColor, "ube", "sakura", "hojicha"]);

  function read(key) {
    try { return window.localStorage.getItem(key); }
    catch { return null; }
  }

  function save(key, value) {
    try { window.localStorage.setItem(key, value); }
    catch { /* Preferences still work for the current page. */ }
  }

  let theme = read(themeKey);
  let motion = read(motionKey);
  let color = readColor();
  let lampButton;
  let motionButton;
  let lightingChoices = [];
  let motionChoice;
  let motionStatus;
  let colorChoices = [];

  function readColor() {
    const stored = read(colorKey);
    return colors.has(stored) ? stored : defaultColor;
  }

  function apply() {
    const night = theme === "night" || (theme !== "day" && dark.matches);
    const moving = !reduced.matches && motion !== "paused";
    root.dataset.deskTheme = night ? "night" : "day";
    root.dataset.deskMotion = moving ? "running" : "paused";
    if (root.hasAttribute("data-passport-personalized")) {
      root.dataset.passportColor = color;
    }
    for (const choice of colorChoices) choice.checked = choice.value === color;
    if (lampButton) {
      lampButton.setAttribute("aria-pressed", String(night));
      lampButton.title = night ? "Turn off desk lamp" : "Turn on desk lamp";
    }
    if (motionButton) {
      motionButton.setAttribute("aria-pressed", String(moving));
      motionButton.disabled = reduced.matches;
      motionButton.title = reduced.matches
        ? "Ambient motion is paused by your reduced-motion preference"
        : moving ? "Pause ambient motion" : "Resume ambient motion";
    }
    const selectedTheme = theme === "day" || theme === "night" ? theme : "system";
    for (const choice of lightingChoices) choice.checked = choice.value === selectedTheme;
    if (motionChoice) {
      motionChoice.checked = moving;
      motionChoice.disabled = reduced.matches;
      motionStatus.textContent = reduced.matches
        ? "Paused by your system’s reduced-motion preference."
        : "Controls plant movement, steam and tea ripples.";
    }
  }

  function setTheme(value) {
    root.classList.add("desk-interactive");
    theme = value;
    save(themeKey, theme);
    apply();
  }

  function setMotion(enabled) {
    motion = enabled ? "running" : "paused";
    save(motionKey, motion);
    apply();
  }

  // Apply preferences before the desk stylesheet can paint.
  apply();
  dark.addEventListener("change", apply);
  reduced.addEventListener("change", apply);
  window.addEventListener("storage", (event) => {
    if (event.key === themeKey || event.key === null) theme = read(themeKey);
    if (event.key === motionKey || event.key === null) motion = read(motionKey);
    if (event.key === colorKey || event.key === null) color = readColor();
    apply();
  });
  window.addEventListener("pageshow", (event) => {
    if (event.persisted) {
      theme = read(themeKey);
      motion = read(motionKey);
      color = readColor();
      apply();
    }
  });

  document.addEventListener("DOMContentLoaded", () => {
    lampButton = document.querySelector("button[data-desk-lamp]");
    motionButton = document.querySelector("button[data-desk-motion]");
    const appearance = document.querySelector("[data-settings-appearance]");
    if (appearance) {
      colorChoices = appearance.querySelectorAll('input[name="passport-color"]');
      lightingChoices = appearance.querySelectorAll('input[name="desk-lighting"]');
      motionChoice = appearance.querySelector("[data-settings-motion]");
      motionStatus = appearance.querySelector("#ambient-motion-status");
      for (const choice of colorChoices) {
        choice.addEventListener("change", () => {
          color = choice.value;
          save(colorKey, color);
          apply();
        });
      }
      for (const choice of lightingChoices) {
        choice.addEventListener("change", () => setTheme(choice.value));
      }
      motionChoice.addEventListener("change", () => setMotion(motionChoice.checked));
      appearance.querySelector("[data-restore-appearance]").addEventListener("click", () => {
        color = defaultColor;
        theme = "system";
        motion = "running";
        root.classList.add("desk-interactive");
        save(colorKey, color);
        save(themeKey, theme);
        save(motionKey, motion);
        apply();
        appearance.querySelector("[data-appearance-status]").textContent = "Default appearance restored.";
      });
      appearance.addEventListener("change", () => {
        appearance.querySelector("[data-appearance-status]").textContent = "";
      });
      appearance.hidden = false;
    }
    apply();
    if (lampButton) {
      lampButton.hidden = false;
      lampButton.addEventListener("click", () => {
        setTheme(root.dataset.deskTheme === "night" ? "day" : "night");
      });
    }
    if (motionButton) {
      motionButton.hidden = false;
      motionButton.addEventListener("click", () => {
        setMotion(root.dataset.deskMotion !== "running");
      });
    }
  });
})();
