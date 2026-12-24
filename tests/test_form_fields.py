"""
Confere se todo campo que uma rota lê do formulário (request.form.get('x'), request.form['x'],
request.form.getlist('x')) existe com name="x" na tela que envia esse formulário.

Por quê: se um campo muda de nome na tela e a rota continua lendo o nome antigo, ela recebe vazio
e pode apagar o dado em silêncio. Este teste pega isso antes do deploy.

Rodar na pasta do site:
    .venv/bin/python -m unittest discover tests
"""
import ast
import os
import re
import unittest

SITE_FOLDER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APP_FILE = os.path.join(SITE_FOLDER, 'app.py')
TEMPLATES_FOLDER = os.path.join(SITE_FOLDER, 'templates')

# Campo que não vem de um <input> da tela: o token de segurança é posto por static/js/csrf.js em todo formulário.
FIELDS_ADDED_BY_JAVASCRIPT = {'csrf_token'}

# Rota (ou função auxiliar) em app.py → telas que enviam o formulário dela.
FORMS_OF_EACH_ROUTE = {
    'login': ['auth/login.html'],
    'register': ['auth/register.html'],
    'forum_new': ['forum/create.html', '_post_editor.html'],
    'forum_edit': ['forum/create.html', '_post_editor.html'],
    'save_comment': ['_comments.html'],  # função auxiliar dos comentários do fórum e da timeline
    'forum_status': ['forum/post.html'],
    'history_new': ['history/create.html', '_post_editor.html'],
    'history_edit': ['history/create.html', '_post_editor.html'],
    'admin_ban': ['admin/users.html'],
    'admin_change_role': ['admin/users.html'],
    'admin_version_new': ['admin/versions.html'],
    'admin_version_edit': ['admin/versions.html'],
    'admin_version_players': ['admin/versions.html'],
    'admin_former_players_new': ['admin/former_players.html'],
    'admin_former_player_edit': ['admin/former_players.html'],
    'chosen_version_ids': ['admin/former_players.html'],  # função auxiliar das duas rotas de jogadores antigos
    'admin_settings': ['admin/settings.html'],
    'admin_permissions': ['admin/permissions.html'],
    'admin_achievements': ['admin/achievements.html'],
}


def is_request_form(node):
    """O nó é "request.form"?"""
    return (isinstance(node, ast.Attribute) and node.attr == 'form'
            and isinstance(node.value, ast.Name) and node.value.id == 'request')


def form_fields_read_by_each_route():
    """{nome_da_função: {campos lidos}} lendo o código do app.py (sem rodar o site)."""
    with open(APP_FILE, encoding='utf-8') as app_file:
        tree = ast.parse(app_file.read())
    fields_by_route = {}
    for function in [node for node in tree.body if isinstance(node, ast.FunctionDef)]:
        fields = set()
        for node in ast.walk(function):
            is_get_call = (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                           and node.func.attr in ('get', 'getlist') and is_request_form(node.func.value))
            if is_get_call and node.args and isinstance(node.args[0], ast.Constant):
                fields.add(node.args[0].value)
            is_subscript = isinstance(node, ast.Subscript) and is_request_form(node.value)
            if is_subscript and isinstance(node.slice, ast.Constant):
                fields.add(node.slice.value)
        if fields:
            fields_by_route[function.name] = fields
    return fields_by_route


def field_names_in_templates(template_names):
    names = set()
    for template_name in template_names:
        with open(os.path.join(TEMPLATES_FOLDER, template_name), encoding='utf-8') as template_file:
            names.update(re.findall(r'name="([^"{]+)"', template_file.read()))
    return names


class FormFieldsTest(unittest.TestCase):

    def test_every_route_that_reads_a_form_has_its_screen_listed(self):
        routes_without_screen = sorted(set(form_fields_read_by_each_route()) - set(FORMS_OF_EACH_ROUTE))
        self.assertEqual(routes_without_screen, [],
                         'Rota nova lendo formulário: coloque a tela dela em FORMS_OF_EACH_ROUTE.')

    def test_every_field_read_by_a_route_exists_in_its_screen(self):
        for route, fields in form_fields_read_by_each_route().items():
            with self.subTest(route=route):
                names_in_screen = field_names_in_templates(FORMS_OF_EACH_ROUTE.get(route, []))
                missing = sorted(fields - names_in_screen - FIELDS_ADDED_BY_JAVASCRIPT)
                self.assertEqual(missing, [], f'A rota {route} lê campos que não existem na tela.')


if __name__ == '__main__':
    unittest.main()
