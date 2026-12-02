document.querySelector('#pw').addEventListener('keydown', (event) => {
  if (event.key === 'Enter') event.target.form.requestSubmit();
});
