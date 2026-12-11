export function Profile() {
  return (
    <form>
      <input name="full_name" type="text" />
      <input name="email" type="email" />
      <input
        name="mobile"
        type="tel"
        autoComplete="tel"
      />
      <a href="https://help.example.net/privacy">Help</a>
    </form>
  )
}
