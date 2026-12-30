import { html, live } from './dom.js';
import { icon } from './icons.js';
import { t } from './i18n.js';
/** Installing is offered only when the browser says it is possible, or explained on iPhone and iPad where it is manual. */
let offer = null;
const watchers = new Set();
addEventListener('beforeinstallprompt', e => { e.preventDefault(); offer = e; watchers.forEach(f => f()); });
addEventListener('appinstalled', () => { offer = null; watchers.forEach(f => f()); });
export const installed = () => matchMedia('(display-mode: standalone)').matches || navigator.standalone === true;
const isApple = () => /iPad|iPhone|iPod/.test(navigator.userAgent) || (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1);
export function installBox({ quiet = true } = {}) {
  const el = live(() => {
    if (installed()) return quiet ? '' : html`<p class="row">${icon('check')}${t('FitNova is installed on this device.')}</p>`;
    if (offer) return html`<button class="btn" onclick=${async () => { offer.prompt(); await offer.userChoice; offer = null; el.update(); }}>${icon('download')}${t('Install FitNova')}</button>`;
    if (isApple()) return html`<p class="small">${t('On iPhone or iPad, open the Share menu in Safari and choose “Add to Home Screen”.')}</p>`;
    return quiet ? '' : html`<p class="small muted">${t('This browser has not offered installation. FitNova works fully in the browser.')}</p>`;
  });
  watchers.add(() => el.isConnected && el.update());
  return el;
}
