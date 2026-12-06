import { ADMIN_PAGES } from './ADMIN_PAGES.js';
import { CLIENT_PAGES } from './CLIENT_PAGES.js';
import { PAGE_FEATURE } from './PAGE_FEATURE.js';
export function pagesForSession(session) {
  if (session.role === 'admin') return ADMIN_PAGES;
  const features = session.features || {};
  return CLIENT_PAGES.filter(page => page === 'tools' ? features.cron !== false || features.php !== false || features.websites !== false : !PAGE_FEATURE[page] || features[PAGE_FEATURE[page]] !== false);
}
