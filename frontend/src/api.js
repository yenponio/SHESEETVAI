export const STUDENT_API = "http://127.0.0.1:8000/api/students/";

async function send(url, options) {
  const response = await fetch(url, options);
  const data = await response.json().catch(() => ({}));
  if (!response.ok || data.success === false) {
    const failure = new Error(data.message || data.detail || "Request failed. Please try again.");
    failure.field = data.field;
    throw failure;
  }
  return data;
}

// POST JSON and surface the backend's own message on failure.
export function postJson(url, body) {
  return send(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
}

// Multipart request (used when an ID photo may be uploaded). The browser sets the boundary header.
export function sendForm(url, method, formData) {
  return send(url, { method, body: formData });
}
