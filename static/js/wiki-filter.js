/*
 * Campo de busca das listas da Wiki: <input data-filter-list="#lista">.
 * Esconde os itens da lista cujo data-filter-text não contém o que foi digitado.
 */
document.querySelectorAll('[data-filter-list]').forEach((searchInput) => {
  const list = document.querySelector(searchInput.dataset.filterList);
  searchInput.addEventListener('input', () => {
    const typed = searchInput.value.trim().toLowerCase();
    list.querySelectorAll('[data-filter-text]').forEach((row) => {
      row.classList.toggle('d-none', typed !== '' && !row.dataset.filterText.includes(typed));
    });
  });
});
