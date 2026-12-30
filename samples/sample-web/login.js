// Gửi email và mật khẩu sang sample-auth-api, hiện thông báo server trả về.
const API = window.API_URL || 'http://127.0.0.1:8000';
const $ = id => document.getElementById(id);

function show(text, ok) {
  $('msg').textContent = text;
  $('msg').className = ok ? 'ok' : 'no';
}

$('form').addEventListener('submit', async event => {
  event.preventDefault();
  show('', false);
  try {
    const response = await fetch(`${API}/login`, {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({email: $('email').value, password: $('password').value}),
    });
    const body = await response.json();
    show(body.message, response.ok);
  } catch {
    show('Không kết nối được máy chủ', false);
  }
});
