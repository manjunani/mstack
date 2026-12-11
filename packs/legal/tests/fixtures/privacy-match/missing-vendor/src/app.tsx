import * as Sentry from '@sentry/react'
import { loadStripe } from '@stripe/stripe-js'

Sentry.init({ dsn: 'https://abc123@o0.ingest.sentry.io/0' })
const stripe = loadStripe('pk_test_ExampleOnlyForTests000')

export async function forecast(city: string) {
  const res = await fetch(`https://api.weatherly.example/v1/forecast?city=${city}`)
  return res.json()
}

export async function saveProfile(profile: object) {
  return fetch('https://app.example.org/api/profile', { method: 'POST', body: JSON.stringify(profile) })
}
