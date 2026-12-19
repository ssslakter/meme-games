from starlette.testclient import TestClient

from meme_games.apps.word_packs.domain import WordPackRepo
from meme_games.apps.word_packs.routes import words_from_upload
from meme_games.core import DI
from meme_games.main import app

HEADERS = {'user-agent': 'Mozilla/5.0 Firefox', 'HX-Request': 'true'}
BROWSER = {'user-agent': 'Mozilla/5.0 Firefox'}


def _save_button(html: str) -> str:
    return html.split('>Save<', 1)[0].rsplit('<button', 1)[-1]


def test_looking_at_someone_elses_pack_leaves_save_enabled():
    with TestClient(app, client=('10.8.8.2', 1)) as client:
        client.get('/word_packs', headers=BROWSER)
        foreign = next(p for p in DI.get(WordPackRepo).get_all() if not p.author_id)
        opened = client.post(f'/word_packs/editor?id={foreign.id}', headers=HEADERS)
        assert opened.status_code == 200 and 'disabled' in _save_button(opened.text)
        created = client.post('/word_packs/new_creation', headers=HEADERS)
        assert created.status_code == 200 and 'disabled' not in _save_button(created.text)


def test_words_from_upload_rejects_undecodable_bytes():
    from starlette.exceptions import HTTPException
    import pytest
    with pytest.raises(HTTPException) as error:
        words_from_upload(b'\xff\xfe\x00')
    assert error.value.status_code == 400


def test_words_from_upload_reads_common_txt_encodings():
    assert words_from_upload('кот\nпёс\n'.encode('utf-8')) == 'кот\nпёс\n'
    assert words_from_upload(b'\xef\xbb\xbfapple\npear\n') == 'apple\npear\n'
    assert words_from_upload('кот\nпёс\n'.encode('cp1251')) == 'кот\nпёс\n'
    assert words_from_upload('кот\nпёс\n'.encode('utf-16')) == 'кот\nпёс\n'


def test_upload_fills_the_editor_so_the_pack_can_be_named_and_saved():
    raw = 'кот\nпёс\n'.encode('cp1251')
    with TestClient(app, client=('10.8.8.1', 1)) as client:
        client.get('/word_packs', headers=BROWSER)
        uploaded = client.post('/word_packs/upload', headers=HEADERS,
                               files={'file': ('звери.txt', raw, 'text/plain')})
        assert uploaded.status_code == 200
        assert 'name="name"' in uploaded.text and 'value="звери"' in uploaded.text
        assert 'кот' in uploaded.text and '>Save<' in uploaded.text
        assert all(p.name != 'звери' for p in DI.get(WordPackRepo).get_all())

        saved = client.post('/word_packs/save', headers=HEADERS,
                            data={'id': 'pack-zveri', 'name': 'Звери', 'words': 'кот\nпёс\n'})
        assert saved.status_code == 200
        assert 'hx-swap-oob="true"' in saved.text and 'Звери' in saved.text
        pack = DI.get(WordPackRepo).get_by_id('pack-zveri')
        assert pack.name == 'Звери' and pack.words == ['кот', 'пёс']

        # a follow-up change from clearing the file input must not replace the editor
        empty = client.post('/word_packs/upload', headers=HEADERS,
                            files={'file': ('', b'', 'application/octet-stream')})
        assert empty.status_code == 200 and 'name="words"' not in empty.text


def test_personal_history_survives_reload_and_can_be_cleared_per_word_or_pack():
    from meme_games.domain import LobbyService
    repo = DI.get(WordPackRepo)
    pack, other = repo.find('Prompts'), repo.find('Topics')
    with TestClient(app, headers=BROWSER) as client:
        client.get('/hivemind/my-history')
        uid = DI.get(LobbyService).lobbies['my-history'].host.uid
        repo.remember(pack.id, uid, ['Кот', 'Тёплый чай'])
        repo.remember(pack.id, uid, ['КОТ'])
        repo.remember(pack.id, 'neighbor', ['Кот', 'Private'])
        repo.remember(other.id, uid, ['Кот'])
        assert WordPackRepo(repo.db).seen_words(pack.id, uid) == ['Кот', 'Тёплый чай']
        library = client.get('/word_packs').text
        assert 'My history · 2' in library and 'Private' not in library
        params = dict(id=pack.id, uid='neighbor')
        history = client.get('/word_packs/history', params=params, headers=HEADERS).text
        assert 'Кот' in history and 'Тёплый чай' in history and 'Private' not in history
        result = client.post('/word_packs/forget_word', data={**params, 'word': 'кот'}, headers=HEADERS)
        assert 'My history · 1' in result.text and 'Тёплый чай' in result.text
        assert 'Кот' not in result.text
        cleared = client.post('/word_packs/clear_history', data=params, headers=HEADERS)
        assert 'My history · 0' in cleared.text and not repo.seen_words(pack.id, uid)
        assert set(repo.seen_words(pack.id, 'neighbor')) == {'Кот', 'Private'}
        assert repo.seen_words(other.id, uid) == ['Кот']
