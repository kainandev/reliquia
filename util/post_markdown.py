"""
Texto dos posts e comentários (Markdown) virando HTML, do jeito que o GitHub e o Obsidian mostram:

- ![descrição](endereço) mostra a imagem no ponto do texto onde ela foi colocada.
- Um link do YouTube sozinho numa linha vira o vídeo tocando ali mesmo (embed).

Segurança: safe_mode='escape' transforma qualquer HTML digitado em texto (bloqueia XSS).
Depois disso, só entra HTML montado aqui, com o id do vídeo conferido letra por letra.
"""
import html
import re

import markdown2

MARKDOWN_EXTRAS = ['fenced-code-blocks', 'tables', 'strike', 'task_list', 'header-ids', 'cuddled-lists']

# Id de vídeo do YouTube: sempre 11 caracteres entre letras, números, "-" e "_".
YOUTUBE_VIDEO_ID = r'(?P<video_id>[A-Za-z0-9_-]{11})'
YOUTUBE_ADDRESS = (
    r'https?://(?:www\.|m\.)?'
    r'(?:youtube\.com/(?:watch\?(?:[^"<\s]*?&(?:amp;)?)?v=|shorts/|live/|embed/)|youtu\.be/)'
    + YOUTUBE_VIDEO_ID +
    r'(?P<rest>[^"<\s]*)'
)
# O parágrafo inteiro é só o link (escrito solto, entre <> ou como [texto](link)).
PARAGRAPH_WITH_ONLY_YOUTUBE_LINK = re.compile(
    r'<p>\s*(?:<a href="' + YOUTUBE_ADDRESS + r'"[^>]*>[^<]*</a>|'
    + YOUTUBE_ADDRESS.replace('video_id', 'video_id_plain').replace('rest', 'rest_plain') + r')\s*</p>')
START_TIME_IN_ADDRESS = re.compile(r'[?&;](?:t|start)=(?:(?P<minutes>\d+)m)?(?P<seconds>\d+)s?')

IMAGE_IN_MARKDOWN = re.compile(r'!\[[^\]]*\]\((?P<address>[^)\s]+)')
IMAGE_TAG = re.compile(r'<img src="(?P<address>[^"]*)"[^>]*>')


def render_post_markdown(text):
    if not text:
        return ''
    rendered = markdown2.markdown(text, safe_mode='escape', extras=MARKDOWN_EXTRAS)
    rendered = remove_unsafe_image_addresses(rendered)
    rendered = PARAGRAPH_WITH_ONLY_YOUTUBE_LINK.sub(youtube_player_html, rendered)
    return rendered


def is_safe_image_address(address):
    """Imagem só pode ser deste site ("/static/...") ou de endereço https (o R2), nunca javascript:, data: ou outro esquema."""
    if not isinstance(address, str):
        return False
    is_internal = address.startswith('/') and not address.startswith('//')
    return is_internal or address.startswith('https://')


def remove_unsafe_image_addresses(rendered):
    def keep_only_safe(found):
        address = html.unescape(found.group('address'))
        return found.group(0) if is_safe_image_address(address) else ''
    return IMAGE_TAG.sub(keep_only_safe, rendered)


def start_time_in_seconds(rest_of_address):
    found = START_TIME_IN_ADDRESS.search(rest_of_address or '')
    if not found:
        return 0
    return int(found.group('minutes') or 0) * 60 + int(found.group('seconds'))


def youtube_player_html(found):
    video_id = found.group('video_id') or found.group('video_id_plain')
    rest_of_address = html.unescape(found.group('rest') or found.group('rest_plain') or '')
    embed_address = f'https://www.youtube-nocookie.com/embed/{video_id}'
    start_seconds = start_time_in_seconds(rest_of_address)
    if start_seconds:
        embed_address += f'?start={start_seconds}'
    return (
        '<div class="ratio ratio-16x9 my-3 post-video">'
        f'<iframe src="{embed_address}" title="Vídeo do YouTube" loading="lazy" '
        'allow="accelerometer; encrypted-media; gyroscope; picture-in-picture; fullscreen" '
        'referrerpolicy="strict-origin-when-cross-origin"></iframe>'
        '</div>'
    )


def images_in_markdown(text):
    return [found.group('address') for found in IMAGE_IN_MARKDOWN.finditer(text or '')]


def summary_by_whole_paragraphs(text, character_limit):
    """
    Começo do texto para os resumos (timeline), cortado sempre entre parágrafos,
    para nunca partir uma imagem, um vídeo ou um bloco de código no meio.
    """
    text = text or ''
    if len(text) <= character_limit:
        return text
    summary = ''
    for paragraph in re.split(r'\n\s*\n', text):
        if summary and len(summary) + len(paragraph) > character_limit:
            break
        summary = f'{summary}\n\n{paragraph}' if summary else paragraph
        if len(summary) > character_limit:
            break
    if len(summary) > character_limit * 2:
        summary = summary[:character_limit].rsplit(' ', 1)[0] + '…'
    return summary
