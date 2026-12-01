// The Copy and Share buttons next to an invitation link. htmx swaps them in, so clicks are caught on the document.
(() => {
  // Hidden until now: they need JavaScript, and not every browser can share
  function showButtons(root) {
    for (const button of root.querySelectorAll("[data-copy-from]")) button.hidden = false;
    if (navigator.share) {
      for (const button of root.querySelectorAll("[data-share-from]")) button.hidden = false;
    }
  }

  async function copy(input) {
    try {
      await navigator.clipboard.writeText(input.value);
      return true;
    } catch {
      // Not allowed, or not HTTPS: copy the selected text the old way
      input.select();
      return document.execCommand("copy");
    }
  }

  async function share(input, title) {
    try {
      await navigator.share({ title, url: input.value });
      return true;
    } catch (error) {
      return error.name === "AbortError"; // they closed the share menu
    }
  }

  document.addEventListener("click", async (event) => {
    const button = event.target.closest("[data-copy-from], [data-share-from]");
    if (!button) return;
    const copying = "copyFrom" in button.dataset;
    const input = document.getElementById(button.dataset.copyFrom ?? button.dataset.shareFrom);
    const status = document.getElementById(button.dataset.status);
    status.textContent = "";
    if (copying) {
      status.textContent = (await copy(input)) ? "Copied." : "Couldn't copy it. Select the link and copy it yourself.";
    } else if (!(await share(input, button.dataset.title))) {
      status.textContent = "Couldn't share it. Try Copy instead.";
    }
  });

  document.addEventListener("htmx:load", (event) => showButtons(event.target)); // each time htmx swaps something in
  showButtons(document);
})();
