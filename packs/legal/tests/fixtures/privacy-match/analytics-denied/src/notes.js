export async function saveNote(note) {
  return fetch('https://notes.example.com/api/notes', { method: 'POST', body: JSON.stringify(note) })
}
