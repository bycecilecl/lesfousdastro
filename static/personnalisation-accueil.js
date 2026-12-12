(() => {
  const form = document.querySelector('[data-home-customizer]');
  if (!form) return;
  const list = form.querySelector('[data-block-list]');
  const status = form.querySelector('[data-customizer-status]');
  let dragged = null;
  const rows = () => [...list.querySelectorAll('[data-block-key]')];
  const refresh = (item = null, changed = false) => {
    const items = rows();
    items.forEach((row, index) => {
      row.querySelector('[data-block-position]').value = String(index + 1);
      row.querySelector('[data-move="up"]').disabled = index === 0;
      row.querySelector('[data-move="down"]').disabled = index === items.length - 1;
      const visible = row.querySelector('input[type="checkbox"]').checked;
      row.classList.toggle('home-customizer-row--hidden', !visible);
      row.querySelector('[data-visible-label]').textContent = visible ? 'Affiché' : 'Masqué';
    });
    if (changed) {
      const count = items.filter(row => row.querySelector('input[type="checkbox"]').checked).length;
      const position = item ? `${item.dataset.blockTitle} : position ${items.indexOf(item) + 1} sur ${items.length}. ` : '';
      status.textContent = `${position}${count} bloc${count > 1 ? 's' : ''} affiché${count > 1 ? 's' : ''}. Enregistre pour conserver ces changements.`;
    }
  };
  list.addEventListener('click', event => {
    const button = event.target.closest('[data-move]');
    if (!button || button.disabled) return;
    const item = button.closest('[data-block-key]');
    const neighbour = button.dataset.move === 'up' ? item.previousElementSibling : item.nextElementSibling;
    if (!neighbour) return;
    if (button.dataset.move === 'up') list.insertBefore(item, neighbour);
    else list.insertBefore(neighbour, item);
    refresh(item, true);
    if (!button.disabled) button.focus();
    else item.querySelector(`[data-move="${button.dataset.move === 'up' ? 'down' : 'up'}"]`).focus();
  });
  list.addEventListener('change', event => {
    const item = event.target.closest('[data-block-key]');
    if (!item) return;
    if (event.target.matches('[data-block-position]')) {
      const index = Number(event.target.value) - 1;
      const others = rows().filter(row => row !== item);
      if (others[index]) list.insertBefore(item, others[index]);
      else list.append(item);
    }
    refresh(item, true);
  });
  list.addEventListener('dragstart', event => {
    const handle = event.target.closest('[data-drag-handle]');
    if (!handle || !event.dataTransfer) { event.preventDefault(); return; }
    dragged = handle.closest('[data-block-key]');
    dragged.classList.add('is-dragging');
    event.dataTransfer.effectAllowed = 'move';
    event.dataTransfer.setData('text/plain', dragged.dataset.blockKey);
  });
  list.addEventListener('dragover', event => {
    if (!dragged) return;
    event.preventDefault();
    event.dataTransfer.dropEffect = 'move';
    const target = event.target.closest('[data-block-key]');
    if (!target || target === dragged) return;
    const rect = target.getBoundingClientRect();
    list.insertBefore(dragged, event.clientY < rect.top + rect.height / 2 ? target : target.nextElementSibling);
  });
  list.addEventListener('drop', event => {
    if (!dragged) return;
    event.preventDefault();
    refresh(dragged, true);
  });
  list.addEventListener('dragend', () => {
    if (!dragged) return;
    dragged.classList.remove('is-dragging');
    refresh(dragged, true);
    dragged = null;
  });
  form.classList.add('is-enhanced');
  refresh();
})();
