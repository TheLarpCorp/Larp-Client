/** Svelte action: restart the .pulse ring animation on every click. */
export function pulse(node: HTMLElement) {
  const on = () => {
    node.classList.remove("pulse");
    void node.offsetWidth; // reflow so the animation starts over
    node.classList.add("pulse");
  };
  node.addEventListener("pointerdown", on);
  return { destroy: () => node.removeEventListener("pointerdown", on) };
}
