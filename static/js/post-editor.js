/*
 * Editor dos posts (Fórum e História), parecido com o do GitHub e do Obsidian:
 *
 * - Imagem: botão "Imagem", arrastar o arquivo para dentro do texto ou colar (Ctrl+V) um print.
 *   A imagem é enviada e entra no texto como ![](endereço), exatamente onde o cursor está.
 * - Vídeo do YouTube: botão "Vídeo" pede o link e coloca ele numa linha sozinha.
 *   No post publicado, essa linha vira o vídeo tocando ali mesmo.
 * - Visualizar: mostra o post como ele vai ficar (o próprio servidor monta o HTML).
 *
 * Configuração pelo <textarea id="editor">:
 *   data-autosave-id   nome do rascunho guardado no navegador
 *   data-can-upload    "1" se a pessoa pode enviar imagens
 *   data-placeholder   texto de exemplo
 *   data-min-height    altura mínima do editor
 */
(function () {
  const textArea = document.getElementById('editor');
  const canUploadImages = textArea.dataset.canUpload === '1';
  const youtubeAddressPattern = /^https?:\/\/(www\.|m\.)?(youtube\.com\/(watch\?|shorts\/|live\/)|youtu\.be\/)\S+$/i;

  function uploadImageFile(file, whenUploaded, whenFailed) {
    const formData = new FormData();
    formData.append('file', file);
    fetch('/upload', { method: 'POST', body: formData })
      .then((response) => response.json())
      .then((answer) => (answer.url ? whenUploaded(answer.url) : whenFailed(answer.error || 'Erro ao enviar a imagem')))
      .catch(() => whenFailed('Erro ao enviar a imagem'));
  }

  function showServerPreview(markdownText, previewElement) {
    fetch('/markdown-preview', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ text: markdownText }),
    })
      .then((response) => response.json())
      .then((answer) => { previewElement.innerHTML = answer.html || ''; })
      .catch(() => { previewElement.textContent = 'Não foi possível montar a pré-visualização.'; });
    return '<p class="text-mc-muted">Montando a pré-visualização…</p>';
  }

  function insertOnItsOwnLine(editor, text) {
    const codeMirror = editor.codemirror;
    const cursor = codeMirror.getCursor();
    const currentLine = codeMirror.getLine(cursor.line);
    const needsLineBefore = currentLine.trim() !== '';
    codeMirror.replaceSelection((needsLineBefore ? '\n\n' : '') + text + '\n\n');
    codeMirror.focus();
  }

  function openYoutubeWindow(editor) {
    const modalElement = document.getElementById('youtubeModal');
    const addressInput = document.getElementById('youtubeAddress');
    const errorText = document.getElementById('youtubeAddressError');
    const modal = bootstrap.Modal.getOrCreateInstance(modalElement);
    addressInput.value = '';
    errorText.classList.add('d-none');
    modalElement.addEventListener('shown.bs.modal', () => addressInput.focus(), { once: true });

    document.getElementById('youtubeInsertButton').onclick = function () {
      const address = addressInput.value.trim();
      if (!youtubeAddressPattern.test(address)) {
        errorText.classList.remove('d-none');
        return;
      }
      modal.hide();
      insertOnItsOwnLine(editor, address);
    };
    modal.show();
  }

  const toolbar = [
    { name: 'bold', action: EasyMDE.toggleBold, className: 'bi bi-type-bold', title: 'Negrito' },
    { name: 'italic', action: EasyMDE.toggleItalic, className: 'bi bi-type-italic', title: 'Itálico' },
    { name: 'heading', action: EasyMDE.toggleHeadingSmaller, className: 'bi bi-type-h2', title: 'Título' },
    '|',
    { name: 'quote', action: EasyMDE.toggleBlockquote, className: 'bi bi-quote', title: 'Citação' },
    { name: 'unordered-list', action: EasyMDE.toggleUnorderedList, className: 'bi bi-list-ul', title: 'Lista' },
    { name: 'ordered-list', action: EasyMDE.toggleOrderedList, className: 'bi bi-list-ol', title: 'Lista numerada' },
    { name: 'link', action: EasyMDE.drawLink, className: 'bi bi-link-45deg', title: 'Link' },
    '|',
  ];
  if (canUploadImages) {
    toolbar.push({ name: 'upload-image', action: EasyMDE.drawUploadedImage, className: 'bi bi-image', title: 'Imagem (ou arraste e cole no texto)' });
  }
  toolbar.push(
    { name: 'youtube', action: openYoutubeWindow, className: 'bi bi-youtube', title: 'Vídeo do YouTube' },
    '|',
    { name: 'preview', action: EasyMDE.togglePreview, className: 'bi bi-eye no-disable', title: 'Visualizar' },
    { name: 'side-by-side', action: EasyMDE.toggleSideBySide, className: 'bi bi-layout-split no-disable no-mobile', title: 'Lado a lado' },
    { name: 'fullscreen', action: EasyMDE.toggleFullScreen, className: 'bi bi-arrows-fullscreen no-disable no-mobile', title: 'Tela cheia' },
  );

  const editor = new EasyMDE({
    element: textArea,
    spellChecker: false,
    autoDownloadFontAwesome: false,
    autosave: { enabled: true, uniqueId: textArea.dataset.autosaveId, delay: 2000 },
    placeholder: textArea.dataset.placeholder || '',
    minHeight: textArea.dataset.minHeight || '260px',
    toolbar: toolbar,
    status: canUploadImages ? ['upload-image'] : false,
    uploadImage: canUploadImages,
    imageAccept: 'image/png, image/jpeg, image/gif, image/webp',
    imageMaxSize: 8 * 1024 * 1024,
    imageUploadFunction: uploadImageFile,
    imageTexts: {
      sbInit: '',
      sbOnDragEnter: 'Solte a imagem para enviar.',
      sbOnDrop: 'Enviando #images_names#…',
      sbProgress: 'Enviando #file_name#: #progress#%',
      sbOnUploaded: 'Imagem #image_name# colocada no texto.',
      sizeUnits: ' B, KB, MB',
    },
    errorMessages: {
      noFileGiven: 'Escolha uma imagem.',
      typeNotAllowed: 'Envie uma imagem PNG, JPG, GIF ou WEBP.',
      fileTooLarge: 'A imagem #image_name# passa de #image_max_size#.',
      importError: 'Erro ao enviar #image_name#: #error#',
    },
    errorCallback: (message) => showToast(message, 'danger'),
    previewRender: showServerPreview,
  });
  window.postEditor = editor;

  document.querySelectorAll('[data-bs-toggle="tooltip"]').forEach((element) => new bootstrap.Tooltip(element));

  /* Imagens antigas (antes delas irem para o texto) continuam numa lista embaixo do editor. */
  const oldImagesInput = document.getElementById('imageUrlsInput');
  const oldImagesGrid = document.getElementById('oldImagesGrid');
  if (oldImagesInput && oldImagesGrid) {
    let oldImages = [];
    try { oldImages = JSON.parse(oldImagesInput.value) || []; } catch (error) { oldImages = []; }

    function saveAndRedraw() {
      oldImagesInput.value = JSON.stringify(oldImages);
      oldImagesGrid.innerHTML = '';
      document.getElementById('oldImagesSection').classList.toggle('d-none', oldImages.length === 0);
      oldImages.forEach((address, position) => {
        const card = document.createElement('div');
        card.className = 'd-flex flex-column gap-1';
        const image = document.createElement('img');
        image.src = address;
        image.className = 'rounded border border-secondary';
        image.style.cssText = 'width:100%;height:110px;object-fit:cover;';
        const putInTextButton = document.createElement('button');
        putInTextButton.type = 'button';
        putInTextButton.className = 'btn btn-mc-secondary btn-sm';
        putInTextButton.innerHTML = '<i class="bi bi-arrow-up me-1"></i>Pôr no texto';
        putInTextButton.onclick = () => {
          insertOnItsOwnLine(editor, `![](${address})`);
          oldImages.splice(position, 1);
          saveAndRedraw();
        };
        const removeButton = document.createElement('button');
        removeButton.type = 'button';
        removeButton.className = 'btn btn-mc-danger btn-sm';
        removeButton.innerHTML = '<i class="bi bi-trash3 me-1"></i>Tirar';
        removeButton.onclick = () => { oldImages.splice(position, 1); saveAndRedraw(); };
        card.append(image, putInTextButton, removeButton);
        oldImagesGrid.appendChild(card);
      });
    }
    saveAndRedraw();
  }

  /* O conteúdo é obrigatório, mas o <textarea> fica escondido pelo editor, então a conferência é aqui. */
  textArea.form.addEventListener('submit', (event) => {
    const errorBox = document.getElementById('contentError');
    if (editor.value().trim()) {
      errorBox.classList.add('d-none');
      return;
    }
    event.preventDefault();
    errorBox.classList.remove('d-none');
    errorBox.scrollIntoView({ behavior: 'smooth', block: 'center' });
  });
})();
