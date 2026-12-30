function csrf() {
  return document.cookie.match(/(?:^|;\s*)csrftoken=([^;]+)/)?.[1] ?? '';
}

export async function api(path, body) {
  let res;
  try {
    res = await fetch('/api/transfer/' + path, body === undefined ? {} : {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-CSRFToken': csrf() },
      body: JSON.stringify(body),
    });
  } catch {
    throw new Error('No connection. Check your internet and try again.');
  }
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const err = new Error(data.error || 'Something went wrong. Try again.');
    err.status = res.status;
    throw err;
  }
  return data;
}

export const rs = (v) =>
  'Rs. ' + Number(v).toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 });

// Which operator a number belongs to, using the prefixes the server sends.
export function operatorFor(operators, number) {
  return Object.keys(operators || {}).find((op) => operators[op].some((p) => number.startsWith(p)));
}
