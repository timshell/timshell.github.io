// Plausible reads these classes on clicks and records the destination URL.
for (const link of document.querySelectorAll('a[href]')) {
    const { hostname, pathname } = link;
    const paperPDF = (hostname === location.hostname || hostname === 'mayank-agrawal.com') &&
        /^\/papers\/[^/]+\.pdf$/i.test(pathname);
    if (paperPDF || link.matches('.papers > li > a, .publication-meta a[href^="https://doi.org/"]') ||
        (hostname === 'arxiv.org' && pathname === '/abs/2605.06524') ||
        (hostname === 'philpapers.org' && pathname === '/rec/AGRMCF')) {
        link.classList.add('plausible-event-name=Paper+Click');
    } else if (hostname === 'mindsmachinesmarkets.substack.com' ||
               hostname === 'mayankagrawalphd.substack.com' ||
               (hostname === 'substack.com' && pathname.startsWith('/@mindsmachinesmarkets/'))) {
        link.classList.add('plausible-event-name=Substack+Click');
    }
}
