JSON.stringify({
  url: location.href,
  ready: document.readyState,
  htmlLen: document.documentElement ? document.documentElement.outerHTML.length : -1,
  head: document.head ? document.head.innerHTML.slice(0, 600) : '',
  bodyHtml: document.body ? document.body.innerHTML.slice(0, 800) : '',
  scripts: Array.from(document.scripts).map(s => s.src || ('inline:' + (s.textContent || '').length)).slice(0, 20),
  perf: performance.getEntriesByType('resource').slice(-10).map(r => ({ n: r.name.slice(0, 120), d: Math.round(r.duration), s: r.transferSize })),
  cookies: document.cookie.slice(0, 200)
}, null, 1)