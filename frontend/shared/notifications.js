export function notifications(root) {
  return {show(message, error = false) { root.textContent = message; root.classList.toggle('error', error); }};
}
