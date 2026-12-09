"use strict";
const button = document.getElementById("copy");
const status = document.getElementById("copy-status");
if (button) button.addEventListener("click", async () => {
  try {
    await navigator.clipboard.writeText(document.getElementById("commands").textContent);
    status.textContent = "Commands copied.";
  } catch {
    status.textContent = "Select and copy the commands manually.";
  }
});