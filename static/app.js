document.querySelectorAll("form.delete").forEach(f =>
  f.addEventListener("submit", e => { if (!confirm("Delete this task?")) e.preventDefault(); }));
