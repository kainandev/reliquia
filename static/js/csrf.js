/*
 * Proteção CSRF: o servidor recusa qualquer POST sem o token da sessão.
 * Este arquivo coloca o token (que vem no <meta name="csrf-token"> do base.html)
 * em todo formulário POST e em todo fetch() que altera dados neste mesmo site.
 */
(function () {
  const csrfToken = document.querySelector('meta[name="csrf-token"]').content;

  function addTokenToForm(form) {
    if ((form.method || '').toLowerCase() !== 'post') return;
    if (form.querySelector('input[name="csrf_token"]')) return;
    const hiddenInput = document.createElement('input');
    hiddenInput.type = 'hidden';
    hiddenInput.name = 'csrf_token';
    hiddenInput.value = csrfToken;
    form.appendChild(hiddenInput);
  }

  // 1) Todo formulário que já está na página recebe o token assim que ela carrega.
  function addTokenToEveryForm() {
    document.querySelectorAll('form').forEach(addTokenToForm);
  }
  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', addTokenToEveryForm);
  } else {
    addTokenToEveryForm();
  }

  // 2) Formulário criado depois e enviado pelo botão.
  document.addEventListener('submit', function (event) {
    addTokenToForm(event.target);
  }, true);

  // 3) Formulário enviado por código (ex.: onchange="this.form.submit()"), que não dispara o evento submit.
  const originalSubmit = HTMLFormElement.prototype.submit;
  HTMLFormElement.prototype.submit = function () {
    addTokenToForm(this);
    return originalSubmit.call(this);
  };

  const originalFetch = window.fetch;
  window.fetch = function (resource, options) {
    options = options || {};
    const method = (options.method || 'GET').toUpperCase();
    const address = new URL(typeof resource === 'string' ? resource : resource.url, window.location.href);
    const isSameSite = address.origin === window.location.origin;
    if (isSameSite && method !== 'GET') {
      options.headers = new Headers(options.headers || {});
      options.headers.set('X-CSRF-Token', csrfToken);
    }
    return originalFetch(resource, options);
  };
})();
