// Made-up example app for a test.
export function validateLogin(form) {
  const domain = form.email.split("@")[1].toLowerCase();
  return domain.length > 0 && form.password.length >= 8;
}
