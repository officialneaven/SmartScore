'use strict';

const observe = () => {
  if (location.href.includes('/watch?') === false) {
    return;
  }

  const player = [...document.querySelectorAll('.html5-video-player')].filter(a => a.offsetHeight)
    .sort((a, b) => {
      return b.offsetHeight - a.offsetHeight;
    }).shift();

  if (!player) {
    return;
  }
  const svgns = 'http://www.w3.org/2000/svg';
  const settings = document.querySelector('.ytp-settings-button');
  const repeat = document.querySelector('.ytp-repeat-button');
  if (settings && !repeat) {
    const isOld = settings.querySelector('svg[height="100%"]');
    const repeat = Object.assign(settings.cloneNode(true), {
      textContent: '',
      style: '', // settings button might be hidden
      title: 'Loop\n\nUse the extension manager to assign a keyboard shortcut to this button.',
      ariaLabel: 'Repeat'
    });
    repeat.classList.replace('ytp-settings-button', 'ytp-repeat-button');
    repeat.removeAttribute('aria-controls');
    repeat.removeAttribute('aria-expanded');
    repeat.removeAttribute('aria-haspopup');
    repeat.removeAttribute('data-tooltip-target-id');

    // Official SVG re-scaled
    const svg = document.createElementNS(svgns, 'svg');
    if (isOld) {
      svg.setAttribute('width', '100%');
    }
    else {
      svg.setAttribute('width', '24');
      svg.style.scale = '1.5';
      svg.style['transform-origin'] = 'center';
    }
    svg.setAttribute('version', '1.1');
    svg.setAttribute('viewBox', '0 0 24 24');
    const path = document.createElementNS(svgns, 'path');
    path.setAttribute('d', 'm8.55 8.55h6.5v1.95l2.6-2.6-2.6-2.6v1.95h-7.8v3.9h1.3v-2.6zm6.5 6.5h-6.5v-1.95l-2.6 2.6 2.6 2.6v-1.95h7.8v-3.9h-1.3v2.6z');
    svg.appendChild(path);
    repeat.appendChild(svg);
    settings.parentNode.insertBefore(repeat, settings);
    player.dataset.yrbuuid = crypto.randomUUID();


    const update = () => {
      chrome.runtime.sendMessage({
        method: 'get_state',
        uuid: player.dataset.yrbuuid
      }, resp => {
        const b = resp === true || resp === 'true';
        path.setAttribute('fill', b ? '#fff' : '#888');
        repeat.state = resp;
      });
    };

    // try to capture loop changes from native context menu
    document.addEventListener('click', update);
    player.addEventListener('update', update);

    // toggle loop state
    repeat.addEventListener('click', () => chrome.runtime.sendMessage({
      method: 'toggle_repeat',
      uuid: player.dataset.yrbuuid
    }, resp => {
      path.setAttribute('fill', resp === true || resp === 'true' ? '#fff' : '#888');
      repeat.state = resp;
    }));
    update();
  }
  // enable native loop between navigation
  else {
    chrome.runtime.sendMessage({
      method: 'get_state',
      uuid: player.dataset.yrbuuid
    }, resp => {
      if (resp === false && repeat.state === true) {
        repeat.click();
      }
    });
  }
};

addEventListener('yt-navigate-finish', () => observe());
