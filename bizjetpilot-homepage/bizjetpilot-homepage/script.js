// Mobile navigation
const menu = document.querySelector('.menu');
const nav = document.querySelector('#nav');

if (menu && nav) {
  menu.addEventListener('click', () => {
    const open = nav.classList.toggle('open');
    menu.setAttribute('aria-expanded', String(open));
  });
}

// Search and category filtering
const search = document.querySelector('[data-filter]');
const category = document.querySelector('[data-category-filter]');

function filterCards() {
  const query = search
    ? search.value.toLowerCase().trim()
    : '';

  const selectedCategory = category
    ? category.value
    : '';

  let shown = 0;

  document.querySelectorAll('[data-list] .card').forEach(card => {
    const matchesSearch = card.textContent
      .toLowerCase()
      .includes(query);

    const matchesCategory =
      !selectedCategory ||
      card.dataset.category === selectedCategory;

    const match = matchesSearch && matchesCategory;

    card.hidden = !match;

    if (match) shown++;
  });

  const empty = document.querySelector('.noresults');

  if (empty) {
    empty.hidden = shown !== 0 || (!query && !selectedCategory);
  }
}

if (search) {
  search.addEventListener('input', filterCards);
}

if (category) {
  category.addEventListener('change', filterCards);
}
