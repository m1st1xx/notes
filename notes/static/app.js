"use strict";

document.addEventListener("DOMContentLoaded", () => {
  // UTC timestamps -> local time
  document.querySelectorAll("time[datetime]").forEach((el) => {
    const d = new Date(el.getAttribute("datetime"));
    if (!isNaN(d)) el.textContent = d.toLocaleString(document.documentElement.lang, {
      year: "numeric", month: "short", day: "numeric", hour: "2-digit", minute: "2-digit",
    });
  });

  // Confirm before delete
  document.querySelectorAll("form.js-confirm").forEach((form) => {
    form.addEventListener("submit", (e) => {
      if (!confirm(form.dataset.confirm)) e.preventDefault();
    });
  });

  // Copy message text; Clipboard API needs HTTPS or localhost, so fall back to execCommand.
  document.querySelectorAll(".js-copy").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const text = btn.closest(".msg").querySelector(".msg-text").textContent;
      let ok = false;
      if (navigator.clipboard && window.isSecureContext) {
        try { await navigator.clipboard.writeText(text); ok = true; } catch (_) { /* fall back */ }
      }
      if (!ok) {
        const ta = document.createElement("textarea");
        ta.value = text;
        ta.setAttribute("readonly", "");
        ta.style.position = "fixed";
        ta.style.opacity = "0";
        document.body.appendChild(ta);
        ta.select();
        try { ok = document.execCommand("copy"); } catch (_) { ok = false; }
        ta.remove();
      }
      if (ok) {
        const label = btn.textContent;
        btn.textContent = btn.dataset.copied;
        setTimeout(() => { btn.textContent = label; }, 1500);
      }
    });
  });

  // Composer: chosen file name, auto-grow textarea, Ctrl/Cmd+Enter to send
  const fileInput = document.getElementById("file-input");
  const fileChosen = document.getElementById("file-chosen");
  const textInput = document.getElementById("text-input");
  const composer = document.getElementById("composer");
  if (fileInput) {
    fileInput.addEventListener("change", () => {
      const f = fileInput.files[0];
      fileChosen.textContent = f ? "📎 " + f.name : "";
      fileChosen.hidden = !f;
    });
  }
  if (textInput) {
    const grow = () => {
      textInput.style.height = "auto";
      textInput.style.height = textInput.scrollHeight + 2 + "px";
    };
    textInput.addEventListener("input", grow);
    textInput.addEventListener("keydown", (e) => {
      if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) {
        e.preventDefault();
        composer.requestSubmit();
      }
    });
  }
  if (composer) {
    composer.addEventListener("submit", () => {
      composer.querySelector("button[type=submit]").disabled = true;
    });
  }

  // Start at the newest message and stay there while images load, unless the user scrolled up.
  const feed = document.getElementById("feed");
  if (feed) {
    let stick = true;
    const toBottom = () => { if (stick) feed.scrollTop = feed.scrollHeight; };
    feed.addEventListener("scroll", () => {
      stick = feed.scrollHeight - feed.scrollTop - feed.clientHeight < 40;
    });
    feed.querySelectorAll("img").forEach((img) => img.addEventListener("load", toBottom));
    toBottom();
  }
});
