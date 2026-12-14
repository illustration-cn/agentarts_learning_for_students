/* Render model Markdown and TeX without trusting model-supplied HTML. */
(function () {
  'use strict';

  const mathPattern = /\$\$([\s\S]+?)\$\$|\\\[([\s\S]+?)\\\]|\\\(([\s\S]+?)\\\)|(?<!\\)\$([^\n$]+?)\$/g;

  function renderRichText(element, source) {
    const text = String(source ?? '');
    if (!window.marked?.parse || !window.DOMPurify?.sanitize || !window.katex?.render) {
      element.textContent = text;
      return;
    }

    const formulas = [];
    const prefix = 'MATHFORMULA' + Math.random().toString(36).slice(2).toUpperCase();
    const protectedText = text.replace(mathPattern, (original, dollars, square, round, inline) => {
      const index = formulas.length;
      formulas.push({original, latex: dollars ?? square ?? round ?? inline, display: dollars !== undefined || square !== undefined});
      return prefix + index + 'END';
    });

    const html = window.marked.parse(protectedText, {gfm: true, breaks: true});
    element.innerHTML = window.DOMPurify.sanitize(html, {USE_PROFILES: {html: true}, FORBID_TAGS: ['style']});
    element.classList.add('rich-answer');

    element.querySelectorAll('a').forEach(link => {
      try {
        if (!['http:', 'https:'].includes(new URL(link.href, location.href).protocol)) {
          link.removeAttribute('href');
          return;
        }
        link.target = '_blank';
        link.rel = 'noopener noreferrer';
      } catch (_) {
        link.removeAttribute('href');
      }
    });

    if (!formulas.length) return;
    const tokenPattern = new RegExp(prefix + '(\\d+)END', 'g');
    const walker = document.createTreeWalker(element, NodeFilter.SHOW_TEXT);
    const nodes = [];
    while (walker.nextNode()) nodes.push(walker.currentNode);
    for (const node of nodes) {
      if (!node.textContent.includes(prefix)) continue;
      const inCode = !!node.parentElement?.closest('pre, code');
      const fragment = document.createDocumentFragment();
      let cursor = 0;
      for (const match of node.textContent.matchAll(tokenPattern)) {
        const formula = formulas[Number(match[1])];
        if (!formula) continue;
        fragment.append(document.createTextNode(node.textContent.slice(cursor, match.index)));
        if (inCode) {
          fragment.append(document.createTextNode(formula.original));
        } else {
          const math = document.createElement('span');
          try {
            window.katex.render(formula.latex, math, {
              displayMode: formula.display, throwOnError: true, trust: false,
            });
          } catch (_) {
            math.textContent = formula.original;
          }
          fragment.append(math);
        }
        cursor = match.index + match[0].length;
      }
      fragment.append(document.createTextNode(node.textContent.slice(cursor)));
      node.replaceWith(fragment);
    }
  }

  window.renderRichText = renderRichText;
})();
