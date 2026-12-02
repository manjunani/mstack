import moment from 'moment';

const list = document.getElementById('list');

export function render(orders, query) {
  list.innerHTML = orders
    .filter((o) => o.note.includes(query))
    .map((o) => `<li>${o.note} - ${moment(o.at).format('LL')}</li>`)
    .join('');
}

window.addEventListener('scroll', () => {
  document.getElementById('top').classList.toggle('small', window.scrollY > 40);
});

document.addEventListener('keydown', (e) => {
  if (e.keyCode === 27) document.getElementById('confirm').hidden = true;
});
