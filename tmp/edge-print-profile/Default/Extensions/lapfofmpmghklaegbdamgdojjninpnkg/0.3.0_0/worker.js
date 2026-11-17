'use strict';

const onMessage = (request, sender, response) => {
  if (request.method === 'toggle_repeat') {
    chrome.scripting.executeScript({
      target: {
        tabId: sender.tab.id,
        frameIds: [sender.frameId]
      },
      world: 'MAIN',
      func: (update, uuid) => {
        let player;
        if (uuid) {
          player = document.querySelector(`[data-yrbuuid="${uuid}"]`);
        }
        if (!player) {
          player = [...document.querySelectorAll('.html5-video-player')].filter(a => a.offsetHeight).sort((a, b) => {
            return b.offsetHeight - a.offsetHeight;
          }).shift();
        }

        const state = player.getLoopVideo();
        player.setLoopVideo(!state);

        // to update the button status when there is no event
        if (update === true) {
          player.dispatchEvent(new Event('update'));
        }

        return player.getLoopVideo();
      },
      args: [request.update || false, request.uuid]
    }).then(a => response(a[0].result));

    return true;
  }
  else if (request.method === 'get_state') {
    chrome.scripting.executeScript({
      target: {
        tabId: sender.tab.id,
        frameIds: [sender.frameId]
      },
      world: 'MAIN',
      func: uuid => {
        let player;
        if (uuid) {
          player = document.querySelector(`[data-yrbuuid="${uuid}"]`);
        }
        if (!player) {
          player = [...document.querySelectorAll('.html5-video-player')].filter(a => a.offsetHeight).sort((a, b) => {
            return b.offsetHeight - a.offsetHeight;
          }).shift();
        }

        return player.getLoopVideo();
      },
      args: [request.uuid]
    }).then(a => response(a[0].result));

    return true;
  }
  else if (request.method === 'get-preferences') {
    chrome.storage.local.get(request.prefs, response);

    return true;
  }
};
chrome.runtime.onMessage.addListener(onMessage);

chrome.commands.onCommand.addListener((command, tab) => {
  if (command === 'toggle_repeat') {
    onMessage({
      method: 'toggle_repeat',
      update: true
    }, {
      tab,
      frameId: 0
    }, () => {});
  }
});

/* FAQs & Feedback */
{
  const {management, runtime: {onInstalled, setUninstallURL, getManifest}, storage, tabs} = chrome;
  if (navigator.webdriver !== true) {
    const {homepage_url: page, name, version} = getManifest();
    onInstalled.addListener(({reason, previousVersion}) => {
      management.getSelf(({installType}) => installType === 'normal' && storage.local.get({
        'faqs': true,
        'last-update': 0
      }, prefs => {
        if (reason === 'install' || (prefs.faqs && reason === 'update')) {
          const doUpdate = (Date.now() - prefs['last-update']) / 1000 / 60 / 60 / 24 > 45;
          if (doUpdate && previousVersion !== version) {
            tabs.query({active: true, lastFocusedWindow: true}, tbs => tabs.create({
              url: page + '&version=' + version + (previousVersion ? '&p=' + previousVersion : '') + '&type=' + reason,
              active: reason === 'install',
              ...(tbs && tbs.length && {index: tbs[0].index + 1})
            }));
            storage.local.set({'last-update': Date.now()});
          }
        }
      }));
    });
    setUninstallURL(page + '&rd=feedback&name=' + encodeURIComponent(name) + '&version=' + version);
  }
}
