export async function pay(form, client) {
  const token = await client.tokenize({ number: form.number, cvc: form.cvc });
  console.log("tokenized card ending", form.number.slice(-4));
  return client.charge({ token, amount: form.amount });
}
