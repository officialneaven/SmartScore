/* Session-owned sheet metadata. No transcription or note timing changes. */
window.ScoreSheetInfo = {
  open({project, meters, keys, save, focusField = 'title'}) {
    document.querySelector('#sheetInfoDialog')?.remove();
    const dialog = document.createElement('dialog');
    dialog.id = 'sheetInfoDialog';
    dialog.className = 'note-lyrics-dialog sheet-info-dialog';
    dialog.setAttribute('aria-labelledby', 'sheetInfoTitle');
    dialog.innerHTML = `<form>
      <header><div><h3 id="sheetInfoTitle">Thông tin bản nhạc</h3><p>Nội dung được lưu cùng phiên và hiển thị trên bản in.</p></div><button type="button" data-close aria-label="Đóng thông tin bản nhạc">×</button></header>
      <label>Tên bài hát<input name="title" required maxlength="200"></label>
      <label>Tiêu đề phụ<input name="subtitle" maxlength="240" placeholder="Phiên bản, phong cách…"></label>
      <div class="sheet-info-grid"><label>Nhạc sĩ<input name="composer" maxlength="160" placeholder="Tên người sáng tác"></label><label>Người viết lời<input name="lyricist" maxlength="160" placeholder="Tên người viết lời"></label></div>
      <p>Điền cùng một tên ở hai ô để hiện “Nhạc và lời”.</p>
      <div class="sheet-info-grid"><label>BPM<input name="bpm" type="number" min="40" max="300" step="0.1" required></label><label>Số chỉ nhịp<select name="meter"></select></label></div>
      <label>Giọng / hóa biểu<select name="key"></select></label>
      <p>Đổi BPM hoặc số chỉ nhịp sẽ chia lại ô nhịp. Vị trí audio, nốt và lời được giữ nguyên. Các mốc đổi tempo riêng trong bài vẫn được giữ.</p>
      <p class="note-lyrics-error" role="status" aria-live="polite"></p>
      <footer><button type="button" data-close>Hủy</button><button type="submit" class="primary">Lưu thông tin</button></footer>
    </form>`;
    const form = dialog.querySelector('form'), meta = project.project || {};
    for (const field of ['title', 'subtitle', 'composer', 'lyricist']) form.elements[field].value = meta[field] || (field === 'title' ? project.lyricsDocument?.title || '' : '');
    form.elements.bpm.value = project.analysis?.manualBpm || meta.tempoMap?.find(t => t.startSample === 0)?.bpm || project.analysis?.detectedBpm || '';
    for (const [name, options, value] of [['meter', meters, project.analysis?.meter || meta.meter || '4/4'], ['key', keys, meta.key || project.analysis?.key || '']]) {
      const select = form.elements[name];
      for (const option of options) select.add(new Option(option.text, option.value));
      if (![...select.options].some(option => option.value === value)) select.add(new Option(value, value));
      select.value = value;
    }
    let saving = false;
    const close = () => { if (!saving) dialog.close(); };
    dialog.querySelectorAll('[data-close]').forEach(button => button.onclick = close);
    dialog.addEventListener('cancel', event => { if (saving) event.preventDefault(); });
    dialog.addEventListener('close', () => dialog.remove());
    dialog.addEventListener('keydown', event => event.stopPropagation());
    form.onsubmit = async event => {
      event.preventDefault();
      if (saving || !form.reportValidity()) return;
      const values = Object.fromEntries(new FormData(form));
      for (const field of ['title', 'subtitle', 'composer', 'lyricist']) values[field] = values[field].trim();
      const status = dialog.querySelector('[role=status]');
      if (!values.title) { status.textContent = 'Nhập tên bài hát.'; form.elements.title.focus(); return; }
      values.bpm = Number(values.bpm);
      saving = true;
      for (const control of form.elements) control.disabled = true;
      status.textContent = 'Đang lưu…';
      try { await save(values); dialog.close(); }
      catch (error) { status.textContent = error.message || 'Chưa lưu được. Thử lưu lại.'; }
      finally { saving = false; for (const control of form.elements) control.disabled = false; }
    };
    document.body.appendChild(dialog);
    dialog.showModal();
    const target = form.elements[focusField] || form.elements.title;
    target.focus();
    if (target.tagName === 'INPUT') target.select();
  }
};
