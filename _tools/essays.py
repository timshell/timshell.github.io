"""Run from the site root. Without --sync, rebuild local indexes and missing cards."""
import argparse
import json
import re
import textwrap
import subprocess
from functools import lru_cache
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import format_datetime, parsedate_to_datetime
from html import escape
from pathlib import Path
from urllib.parse import urlsplit

from lxml import html
from PIL import Image, ImageDraw, ImageFont

SITE = 'https://mayank-agrawal.com'
PROFILE = 'https://mindsmachinesmarkets.substack.com'
POST = 'https://substack.com/@mindsmachinesmarkets/p-'
ESSAYS = Path('essays')
# This post already appears under Proof of Human on the homepage.
SKIP = {'captchas-can-still-detect-ai-agents'}


def fetch(url):
    return subprocess.check_output(['curl', '-fsSL', '--proto', '=https', '--retry', '2',
                                    '--max-time', '30', url])


def load_feed():
    # The profile discards /feed. Discover the publication it links to.
    page = html.fromstring(fetch(PROFILE))
    for link in page.xpath('//a[contains(@href, "utm_campaign=profile_chips")]/@href'):
        host = urlsplit(link).hostname or ''
        if re.fullmatch(r'[a-z0-9-]+\.substack\.com', host):
            feed = fetch('https://' + host + '/feed')
            if 'Minds, Machines, and Markets' in feed.decode('utf-8'):
                return feed
    raise ValueError('Could not identify the publication feed')


@lru_cache(maxsize=None)
def post_link(pub, slug):
    if not re.fullmatch('[a-z0-9-]+', slug):
        raise ValueError('Unexpected article slug')
    post = json.loads(fetch(pub + '/api/v1/posts/' + slug))
    if post['slug'] != slug:
        raise ValueError('Unexpected article')
    return POST + str(int(post['id']))


def font(size, bold=False):
    mac = Path('/System/Library/Fonts/Menlo.ttc')
    if mac.exists():
        return ImageFont.truetype(str(mac), size, index=int(bold))
    return ImageFont.truetype('DejaVuSansMono-Bold.ttf' if bold else 'DejaVuSansMono.ttf', size)


def card(title, path):
    canvas = Image.new('RGB', (1200, 630), 'white')
    draw = ImageDraw.Draw(canvas)
    canvas.paste(Image.open('_tools/portrait.jpg'), (845, 145))
    for size in range(72, 23, -2):
        face = font(size, True)
        lines = textwrap.wrap(title, int(760 / face.getlength('M')), break_on_hyphens=False)
        label = '\n'.join(lines)
        bounds = draw.multiline_textbbox((0, 0), label, font=face, spacing=12)
        if bounds[3] - bounds[1] <= 325 and bounds[2] <= 770:
            break
    else:
        raise ValueError('Title needs manual layout: ' + title)
    y = 313 - (bounds[3] + bounds[1]) // 2
    draw.multiline_text((68, y), label, font=face, spacing=12, fill='#101010')
    draw.text((70, 56), 'Mayank Agrawal', font=font(30), fill='#444444')
    draw.text((70, 540), 'mayank-agrawal.com', font=font(23), fill='#b62220')
    canvas.save(path, quality=93)


def clean_body(raw, pub):
    body = html.fragment_fromstring(raw, create_parent='article')
    allowed = set('p a ol ul li br hr strong b i em sup sub h2 h3 h4 blockquote figure img figcaption pre code'.split())
    for el in list(body.iterdescendants()):
        if not isinstance(el.tag, str) or el.tag in ('script', 'style', 'button', 'iframe', 'svg', 'form'):
            el.drop_tree()
            continue
        if el.tag not in allowed:
            el.drop_tag()
            continue
        attrs = dict(el.attrib)
        el.attrib.clear()
        if el.tag == 'a':
            url = attrs.get('href', '').strip()
            parsed = urlsplit(url)
            if parsed.scheme in ('https', 'http', 'mailto') or url.startswith('#'):
                post = re.fullmatch(r'/p/([a-z0-9-]+)/?', parsed.path)
                if post and url.startswith(pub + '/') and not parsed.fragment:
                    url = post_link(pub, post[1])
                el.set('href', url)
            else:
                el.drop_tag()
        if el.tag == 'img':
            src = attrs.get('src', '')
            if not src.startswith('https://substackcdn.com/'):
                el.drop_tree()
                continue
            el.set('src', src)
            el.set('alt', attrs.get('alt', ''))
    if not body.text_content().strip():
        raise ValueError('Empty post')
    # Escape Liquid delimiters before GitHub Pages builds the site.
    return html.tostring(body, encoding='unicode').replace('{', '&#123;')


def import_new(data):
    existing = set(SKIP)
    for file in ESSAYS.glob('*/index.html'):
        existing.update(html.parse(str(file)).xpath('//footer//a/@data-substack-slug'))
    pub = ET.fromstring(data).findtext('channel/link', '').rstrip('/')
    if not re.fullmatch(r'https://[a-z0-9-]+\.substack\.com', pub):
        raise ValueError('Unexpected publication URL')
    for item in ET.fromstring(data).findall('channel/item'):
        source = item.findtext('link', '').strip()
        slug = source.split('/')[-1]
        if slug in existing or source != pub + '/p/' + slug or not re.fullmatch('[a-z0-9-]+', slug):
            continue
        folder = ESSAYS / slug
        if folder.exists():
            continue
        title = item.findtext('title', '').strip()
        desc = item.findtext('description') or title
        date = parsedate_to_datetime(item.findtext('pubDate')).astimezone(timezone.utc)
        raw = item.findtext('{http://purl.org/rss/1.0/modules/content/}encoded')
        if not raw or not title:
            raise ValueError('Missing title or body for ' + source)
        page = html.parse('_tools/essay.html')
        url = f'{SITE}/essays/{slug}/'
        image = url + 'og.jpg'
        values = {'og:url': url, 'article:published_time': date.isoformat(), 'description': desc}
        for prefix in ('og:', 'twitter:'):
            values.update({prefix + 'title': title, prefix + 'description': desc,
                           prefix + 'image': image, prefix + 'image:alt': title + ' — Mayank Agrawal'})
        for meta in page.xpath('//meta'):
            key = meta.get('property') or meta.get('name')
            if key in values:
                meta.set('content', values[key])
        page.find('.//title').text = title + ' — Mayank Agrawal'
        page.find('.//h1').text = title
        page.find('.//link[@rel="canonical"]').set('href', url)
        original = page.xpath('//footer//a[text()="Read it on Substack"]')[0]
        original.set('href', post_link(pub, slug))
        original.set('data-substack-slug', slug)
        script = page.find('.//script[@type="application/ld+json"]')
        obj = json.loads(script.text)
        obj.update(headline=title, url=url, mainEntityOfPage=url, datePublished=date.isoformat(),
                   image=image, description=desc)
        script.text = json.dumps(obj, indent=4).replace('<', r'\u003c')
        article = page.find('.//article')
        article.getparent().replace(article, html.fromstring(clean_body(raw, pub)))
        output = html.tostring(page, encoding='unicode', doctype='<!DOCTYPE html>')
        folder.mkdir()
        (folder / 'index.html').write_text(output.replace('{%', '&#123;%').replace('{{', '&#123;{'))
        print('Imported', source)


# A post can belong to several topics. Unlisted posts still appear under "all".
TOPICS = {
    'taste-and-the-art-of-reframing': 'cognition science',
    'lets-talk-about-taste': 'science cognition ai',
    'silicon-valley-is-not-ambitious-enough': 'markets personal ai',
    'oxford-and-the-philosopher-ceo': 'philosophy personal',
    'the-integrity-crisis-in-online-research': 'science ai',
    'omaha-as-judgment-day-for-agi': 'ai markets',
    'proof-of-human-as-a-research-agenda': 'ai cognition philosophy',
    'why-i-turned-down-a-tenure-track-professorship': 'personal science',
    'guilty-until-proven-human': 'ai cognition',
    'three-is-more-than-two': 'markets sports',
    'the-cartel': 'markets sports',
    'the-most-interesting-fund-in-the-world': 'markets sports',
}
SUBSCRIBE = 'https://mayankagrawalphd.substack.com/subscribe'


# Reading order is intentional. New essays use topic and date until curated.
RELATED = {
    'taste-and-the-art-of-reframing': (
        'lets-talk-about-taste', 'why-i-turned-down-a-tenure-track-professorship'),
    'lets-talk-about-taste': (
        'taste-and-the-art-of-reframing', 'proof-of-human-as-a-research-agenda'),
    'silicon-valley-is-not-ambitious-enough': (
        'why-i-turned-down-a-tenure-track-professorship', 'omaha-as-judgment-day-for-agi'),
    'oxford-and-the-philosopher-ceo': (
        'why-i-turned-down-a-tenure-track-professorship', 'silicon-valley-is-not-ambitious-enough'),
    'the-integrity-crisis-in-online-research': (
        'guilty-until-proven-human', 'proof-of-human-as-a-research-agenda'),
    'omaha-as-judgment-day-for-agi': (
        'silicon-valley-is-not-ambitious-enough', 'the-most-interesting-fund-in-the-world'),
    'proof-of-human-as-a-research-agenda': (
        'guilty-until-proven-human', 'lets-talk-about-taste'),
    'why-i-turned-down-a-tenure-track-professorship': (
        'silicon-valley-is-not-ambitious-enough', 'oxford-and-the-philosopher-ceo'),
    'guilty-until-proven-human': (
        'proof-of-human-as-a-research-agenda', 'the-integrity-crisis-in-online-research'),
    'three-is-more-than-two': (
        'the-cartel', 'the-most-interesting-fund-in-the-world'),
    'the-cartel': (
        'three-is-more-than-two', 'the-most-interesting-fund-in-the-world'),
    'the-most-interesting-fund-in-the-world': (
        'three-is-more-than-two', 'omaha-as-judgment-day-for-agi'),
}


ARCHIVE_SUBTITLES = {
    'taste-and-the-art-of-reframing': 'Cognitive fatigue, hippocampal replay, and the value of rest',
    'oxford-and-the-philosopher-ceo': 'The surprising practicality of a philosophy degree',
    'the-integrity-crisis-in-online-research': 'The economics of willful ignorance',
    'proof-of-human-as-a-research-agenda': 'Alan Turing, David Marr, and the science of human verification',
    'the-cartel': 'The changing economics of college football across three generations of Mannings',
}


def essay_subtitles():
    home = html.fromstring(Path('index.html').read_text())
    return ARCHIVE_SUBTITLES | {
        Path(link.get('href')).parent.name: link.findtext('span[@class="essay-subtitle"]')
        for link in home.xpath('//ul[@class="writing"]/li/a[span[@class="essay-subtitle"]]')
    }


def localize_essay_links(source, destinations):
    # Only rewrite article anchors. Keep the original HTML and the Substack footer intact.
    before, marker, rest = source.partition('<article>')
    body, end, after = rest.partition('</article>')
    if not marker or not end:
        raise ValueError('Missing essay body')

    def replace_link(match):
        url = urlsplit(match['url'])
        if url.scheme not in ('http', 'https') or url.fragment:
            return match[0]
        target = destinations.get((url.hostname, url.path.rstrip('/')))
        if not target:
            return match[0]
        return match['prefix'] + target + match['quote']

    body = re.sub(r"""(?P<prefix><a\b[^>]*?\shref=(?P<quote>["']))(?P<url>[^"']+)(?P=quote)""",
                  replace_link, body)
    return before + marker + body + end + after


def render_discovery(posts, destinations):
    by_slug = {Path(post[1]).name: i for i, post in enumerate(posts)}
    rows = []
    entries = []
    for index, (date, path, title, desc) in enumerate(posts):
        slug = Path(path).name
        topics = TOPICS.get(slug, '')
        file = ESSAYS / slug / 'index.html'
        source = localize_essay_links(file.read_text(), destinations)
        page = html.fromstring(source)
        words = len(' '.join(page.find('.//article').itertext()).split())
        minutes = max(1, (words + 219) // 220)
        text = escape(title)
        subtitle = escape(desc)
        rows.append(f'        <li data-topics="{topics}">'
                    f'<time datetime="{date:%Y-%m-%d}">{date:%b %-d, %Y}</time>'
                    f'<a href="{slug}/index.html">{text}<span class="essay-subtitle">{subtitle}</span></a></li>')
        entries.append({'@type': 'ListItem', 'position': index + 1, 'name': title, 'url': SITE + path})
        meta = ('<p class="essay-meta"><a href="../../index.html" rel="author">Mayank Agrawal</a> '
                f'<span><time datetime="{date:%Y-%m-%d}">{date:%B %-d, %Y}</time> · {minutes} min read</span></p>')
        header = f'<p class="essay-subtitle">{subtitle}</p>\n    {meta}'
        source = re.sub(r'(<p class="essay-subtitle">.*?</p>\s*)?<p class="essay-meta">.*?</p>',
                        lambda _: header, source, count=1)
        source = re.sub(r'(<meta (?:name|property)="(?:og:|twitter:)?description" content=")[^"]*"',
                        lambda m: m[1] + subtitle + '"', source)
        schema = json.loads(page.find('.//script[@type="application/ld+json"]').text)
        schema['description'] = desc
        schema.update(wordCount=words, timeRequired=f'PT{minutes}M', inLanguage='en')
        if topics:
            schema['keywords'] = topics.split()
        data = json.dumps(schema, ensure_ascii=False, indent=4).replace('<', r'\u003c')
        source = re.sub(r'<script type="application/ld\+json">.*?</script>',
                        lambda _: f'<script type="application/ld+json">\n{data}\n    </script>',
                        source, count=1, flags=re.S)

        def score(i):
            other = TOPICS.get(Path(posts[i][1]).name, '')
            return (-len(set(topics.split()) & set(other.split())), abs(index - i))

        def link(i, label=None):
            target = Path(posts[i][1]).name
            return f'<a href="../{target}/index.html">{label or escape(posts[i][2])}</a>'

        if slug in RELATED:
            related = [by_slug[target] for target in RELATED[slug]]
        else:
            related = sorted((i for i in range(len(posts)) if i != index), key=score)[:2]
        recommendations = ''.join(f'<li>{link(i)}</li>' for i in related)
        nav = []
        if index + 1 < len(posts):
            nav.append(link(index + 1, '← older'))
        nav.append('<a href="../index.html">essay archive</a>')
        if index:
            nav.append(link(index - 1, 'newer →'))
        extra = f'''    <aside class="related">
        <h2>related essays</h2>
        <ul>{recommendations}</ul>
    </aside>'''
        original = html.tostring(page.xpath('//footer/p')[0], encoding='unicode', with_tail=False)
        footer = f'''{extra}
    <footer class="essay-footer">
        {original}
        <p><a href="{SUBSCRIBE}">Subscribe on Substack</a> · <a href="../../feed.xml">RSS</a></p>
        <nav class="pager" aria-label="Essays">{" ".join(nav)}</nav>
    </footer>'''
        before = source.split('</article>', 1)[0]
        file.write_text(before + '</article>\n\n' + footer + '\n</body>\n</html>\n')

    archive = ESSAYS / 'index.html'
    source = archive.read_text()
    graph = {'@context': 'https://schema.org', '@type': 'CollectionPage', 'name': 'Essays by Mayank Agrawal',
             'url': SITE + '/essays/', 'mainEntity': {'@type': 'ItemList', 'itemListElement': entries}}
    data = json.dumps(graph, ensure_ascii=False, indent=2).replace('<', r'\u003c')
    head = source.split('    <!-- archive data -->')[0].split('</head>')[0]
    body = source.split('</head>', 1)[1]
    before, rest = body.split('<ul', 1)
    after = rest.split('</ul>', 1)[1]
    archive.write_text(head + '    <!-- archive data -->\n    <script type="application/ld+json">\n' +
                       data + '\n    </script>\n</head>' + before + '<ul class="archive-list">\n' +
                       '\n'.join(rows) + '\n    </ul>' + after)


def rebuild():
    subtitles = essay_subtitles()
    destinations = {}
    posts = []
    for file in ESSAYS.glob('*/index.html'):
        page = html.parse(str(file), parser=html.HTMLParser(encoding='utf-8'))
        for original in page.xpath('//footer//a[@data-substack-slug]'):
            target = f'../{file.parent.name}/index.html'
            post = urlsplit(original.get('href'))
            destinations[post.hostname, post.path.rstrip('/')] = target
            for publication in (PROFILE, SUBSCRIBE):
                destinations[urlsplit(publication).hostname, '/p/' + original.get('data-substack-slug')] = target
        date = datetime.fromisoformat(page.xpath('//meta[@property="article:published_time"]/@content')[0])
        title = page.find('.//h1').text_content()
        desc = subtitles.get(file.parent.name) or page.xpath('//meta[@name="description"]/@content')[0]
        image = file.with_name('og.jpg')
        if not image.exists():
            card(title, image)
        posts.append((date, '/' + str(file.parent) + '/', title, desc))
    rss = ET.Element('rss', version='2.0')
    channel = ET.SubElement(rss, 'channel')
    ET.SubElement(channel, 'title').text = 'Mayank Agrawal — Essays'
    ET.SubElement(channel, 'link').text = SITE + '/essays/'
    ET.SubElement(channel, 'description').text = 'Essays on minds, machines, and markets.'
    ET.SubElement(channel, 'atom:link', {'xmlns:atom': 'http://www.w3.org/2005/Atom',
                  'href': SITE + '/feed.xml', 'rel': 'self', 'type': 'application/rss+xml'})
    paths = ['/', '/bio/', '/essays/', '/research/']
    posts.sort(reverse=True)
    render_discovery(posts, destinations)
    for date, path, title, desc in posts:
        paths.append(path)
        item = ET.SubElement(channel, 'item')
        for key, value in [('title', title), ('link', SITE + path), ('guid', SITE + path),
                           ('pubDate', format_datetime(date)), ('description', desc)]:
            ET.SubElement(item, key).text = value
    ET.indent(rss)
    ET.ElementTree(rss).write('feed.xml', encoding='utf-8', xml_declaration=True)
    sitemap = ET.Element('urlset', xmlns='http://www.sitemaps.org/schemas/sitemap/0.9')
    for path in paths:
        ET.SubElement(ET.SubElement(sitemap, 'url'), 'loc').text = SITE + path
    ET.indent(sitemap)
    ET.ElementTree(sitemap).write('sitemap.xml', encoding='utf-8', xml_declaration=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--sync', action='store_true')
    args = parser.parse_args()
    if args.sync:
        import_new(load_feed())
    rebuild()
