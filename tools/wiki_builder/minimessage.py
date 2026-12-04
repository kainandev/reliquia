"""
Converte texto no formato MiniMessage do plugin ("<gold><b>Abelha Rainha") em HTML com as cores do Minecraft.

Todo texto passa por html.escape, então o resultado pode ir para a página sem risco.
As cores viram classes CSS (mc-color-gold, mc-bold...) definidas em static/css/wiki.css.
"""
import html
import re

NAMED_COLORS = {
    'black', 'dark_blue', 'dark_green', 'dark_aqua', 'dark_red', 'dark_purple', 'gold', 'gray',
    'dark_gray', 'blue', 'green', 'aqua', 'red', 'light_purple', 'yellow', 'white',
}
DECORATIONS = {
    'b': 'bold', 'bold': 'bold',
    'i': 'italic', 'italic': 'italic', 'em': 'italic',
    'u': 'underlined', 'underlined': 'underlined',
    'st': 'strikethrough', 'strikethrough': 'strikethrough',
    'obf': 'obfuscated', 'obfuscated': 'obfuscated',
}
TAG_PATTERN = re.compile(r'<(/?)([^<>]+)>')
HEX_COLOR_PATTERN = re.compile(r'^#[0-9a-fA-F]{6}$')


def to_html(text, placeholders=None):
    """
    placeholders: valores para tags como <boss> ou <price> (texto puro).
    Tags desconhecidas (como <prefix>) somem.
    """
    placeholders = placeholders or {}
    style_stack = []
    pieces = []
    position = 0
    for match in TAG_PATTERN.finditer(text or ''):
        pieces.append(styled_text(text[position:match.start()], style_stack))
        position = match.end()
        is_closing, tag = match.group(1) == '/', match.group(2).strip()
        tag_name = tag.split(':')[0].lower()

        if tag_name in placeholders:
            pieces.append(styled_text(str(placeholders[tag_name]), style_stack))
        elif tag_name == 'reset':
            style_stack.clear()
        elif is_closing:
            remove_last_style(style_stack, tag_name)
        elif tag_name in NAMED_COLORS or HEX_COLOR_PATTERN.match(tag_name):
            style_stack.append(('color', tag_name))
        elif tag_name in ('color', 'c') and ':' in tag:
            style_stack.append(('color', tag.split(':')[1].lower()))
        elif tag_name in ('gradient', 'rainbow'):
            first_color = tag.split(':')[1].lower() if ':' in tag else 'light_purple'
            style_stack.append(('color', first_color))
        elif tag_name in DECORATIONS:
            style_stack.append(('decoration', DECORATIONS[tag_name]))
    pieces.append(styled_text(text[position:] if text else '', style_stack))
    return ''.join(pieces)


def to_plain_text(text, placeholders=None):
    return html.unescape(re.sub(r'<[^>]+>', '', to_html(text, placeholders)))


def remove_last_style(style_stack, tag_name):
    wanted_decoration = DECORATIONS.get(tag_name)
    for index in range(len(style_stack) - 1, -1, -1):
        kind, value = style_stack[index]
        closes_this_color = kind == 'color' and (tag_name == value or tag_name in ('color', 'c', 'gradient', 'rainbow'))
        closes_this_decoration = kind == 'decoration' and wanted_decoration == value
        if closes_this_color or closes_this_decoration:
            del style_stack[index]
            return


def styled_text(text, style_stack):
    if not text:
        return ''
    css_classes = []
    inline_style = ''
    for kind, value in style_stack:
        if kind == 'decoration':
            css_classes.append(f'mc-{value}')
        elif value in NAMED_COLORS:
            css_classes = [name for name in css_classes if not name.startswith('mc-color-')]
            css_classes.append(f'mc-color-{value}')
            inline_style = ''
        elif HEX_COLOR_PATTERN.match(value):
            css_classes = [name for name in css_classes if not name.startswith('mc-color-')]
            inline_style = f'color:{value}'
    escaped = html.escape(text)
    if not css_classes and not inline_style:
        return escaped
    class_attribute = f' class="{" ".join(css_classes)}"' if css_classes else ''
    style_attribute = f' style="{inline_style}"' if inline_style else ''
    return f'<span{class_attribute}{style_attribute}>{escaped}</span>'
