export function preferredDomain(domains, current = '') {
  const requested = current || new URLSearchParams(window.location.search).get('domain') || '';
  return domains.some(item => item.domain === requested) ? requested : domains[0]?.domain || '';
}
export function domainHref(path, domain) {
  return `${path}?${new URLSearchParams({
    domain
  })}`;
}
