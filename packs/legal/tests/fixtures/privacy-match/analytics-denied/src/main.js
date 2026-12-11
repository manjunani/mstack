import posthog from 'posthog-js'
import { saveNote } from './notes.js'

posthog.init('phc_ExampleKeyOnlyForTests1234567890', { api_host: 'https://eu.posthog.com' })

export function start() {
  posthog.capture('app_opened')
  if (navigator.geolocation) {
    navigator.geolocation.getCurrentPosition((pos) => {
      saveNote({ title: 'Where I was', lat: pos.coords.latitude, lon: pos.coords.longitude })
    })
  }
}
