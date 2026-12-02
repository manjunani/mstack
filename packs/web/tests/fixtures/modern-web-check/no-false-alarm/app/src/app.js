const notes = document.getElementById('notes');
const fmt = new Intl.DateTimeFormat(undefined, { dateStyle: 'medium' });

export function add(title, at) {
  const li = document.createElement('li');
  li.textContent = `${title} (${fmt.format(at)})`;
  notes.append(li);
}

addEventListener('pagehide', () => sessionStorage.setItem('draft-title', document.querySelector('[name=title]').value));
