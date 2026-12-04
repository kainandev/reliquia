/*
 * Tooltip de item no estilo do Minecraft.
 *
 * Cada slot (.mc-slot) traz dentro um <template class="mc-tooltip-content"> com o nome e as linhas
 * do item (já em HTML, gerado pelo servidor). Ao passar o mouse, esse conteúdo vai para uma caixa
 * única que segue o cursor. No celular, tocar no slot mostra; tocar fora esconde.
 */
(function () {
  const tooltip = document.createElement('div');
  tooltip.className = 'mc-tooltip';
  document.body.appendChild(tooltip);
  const DISTANCE_FROM_CURSOR = 14;

  function showFor(slot) {
    const content = slot.querySelector('template.mc-tooltip-content');
    if (!content) return false;
    tooltip.replaceChildren(content.content.cloneNode(true));
    tooltip.classList.add('visible');
    return true;
  }

  function hide() {
    tooltip.classList.remove('visible');
  }

  function moveTo(x, y) {
    const box = tooltip.getBoundingClientRect();
    let left = x + DISTANCE_FROM_CURSOR;
    let top = y - DISTANCE_FROM_CURSOR;
    if (left + box.width > window.innerWidth - 8) left = x - box.width - DISTANCE_FROM_CURSOR;
    if (top + box.height > window.innerHeight - 8) top = window.innerHeight - box.height - 8;
    tooltip.style.left = Math.max(8, left) + 'px';
    tooltip.style.top = Math.max(8, top) + 'px';
  }

  document.addEventListener('mouseover', (event) => {
    const slot = event.target.closest('.mc-slot');
    if (slot && showFor(slot)) moveTo(event.clientX, event.clientY);
  });
  document.addEventListener('mousemove', (event) => {
    if (tooltip.classList.contains('visible')) moveTo(event.clientX, event.clientY);
  });
  document.addEventListener('mouseout', (event) => {
    const slot = event.target.closest('.mc-slot');
    if (slot && !slot.contains(event.relatedTarget)) hide();
  });
  document.addEventListener('touchstart', (event) => {
    const slot = event.target.closest('.mc-slot');
    if (!slot) { hide(); return; }
    const touch = event.touches[0];
    if (showFor(slot)) moveTo(touch.clientX, touch.clientY);
  }, { passive: true });
  window.addEventListener('scroll', hide, { passive: true });
})();
