from meme_games.core import *
from meme_games.domain import *
import fasthtml.common as fh

def UserRemover(uid: str):
    data_classes = ['user', 'username', 'avatar', 'avatar-big', 'notes']
    return tuple(Div(hx_swap_oob=f"delete:[data-{cls}='{uid}']") for cls in data_classes)

def get_avatar_path(u: User):
    filename = u.avatar
    filename = ('/user-content/' + filename) if filename else '/static/images/default-avatar.jpg'
    return filename

def HostBadge():
    """The lobby host, marked the same way in every game."""
    return Span(UkIcon('crown', width=12, height=12), 'Host',
                cls='mg-host-badge', data_ui='host-badge', title='Lobby host')


def UserName(r: User, u: User, is_connected=True, is_host=False, cls='', **kwargs):
    """Renders the user's name as a styled HTML span."""
    return Span(B(u.name) if r==u else u.name,
                    Span('AI', cls='ml-2 rounded-full border px-1.5 py-0.5 text-[.65rem] font-semibold')
                        if u.kind == 'agent' else None,
                    HostBadge() if is_host else None,
                    data_username = u.uid,
                    hx_swap_oob=f"outerHTML:span[data-username='{u.uid}']",
                    data_ui='user-name',
                    # an agent has no websocket, so `is_connected` is never true for one -
                    # dimming it read as "gone" when it was sitting right there playing
                    cls=stringify((cls, 'opacity-50' if not is_connected and u.kind != 'agent' else '')),
                    **kwargs)

def MemberName(r: User, m: LobbyMember, **kwargs):
    return UserName(r, m.user, is_connected=m.is_connected, is_host=m.is_host, **kwargs)


def UserInfo(r: User, user: User, is_connected=True, is_host=False, cls='', avatar_cls='h-10 w-10', **kwargs):
    return Div(
        Span(Avatar(user, cls=f'aspect-square {avatar_cls}'),
             cls=f'relative flex {avatar_cls} shrink-0 overflow-hidden rounded-full bg-secondary'),
        Span(UserName(r, user, is_connected, is_host), cls=f'min-w-0 truncate {TextT.sm} {TextT.medium} {cls}', **kwargs),
        cls='mg-user flex min-w-0 items-center gap-3', data_ui='user')


def Avatar(u: User, cls="aspect-square h-10 w-10", **kwargs):
    return Img(cls=stringify(('mg-avatar', 'rounded-full object-cover', cls)), alt="Avatar", loading="lazy",
               src=get_avatar_path(u), data_avatar=u.uid, data_ui='avatar', **kwargs)
    

def AvatarBig(u: User, cls="w-full h-full bg-cover bg-center bg-no-repeat dark:brightness-75", **kwargs):
    return Div(style=f'background-image: url({get_avatar_path(u)})',
               cls=stringify(('mg-avatar-big', cls)), data_avatar_big=u.uid,
               data_ui='avatar-big', **kwargs)


AVATAR_PICKED_JS = (
    "const f = this.files[0];"
    "document.getElementById('avatar-file-name').textContent = f ? f.name : 'No file chosen';"
    # inline handlers run inside `with (document)`, where a bare `URL` is the document's own URL string
    "if (f) document.getElementById('avatar-preview').src = window.URL.createObjectURL(f);"
)


def IdentitySettings(u: User):
    from ..routes import reset_avatar, save_profile

    return Card(
        H3('Profile'),
        Div(
            Div(
                Avatar(u, id='avatar-preview', cls='h-28 w-28 rounded-full object-cover'),
                Button('Remove avatar', cls=(ButtonT.destructive, 'whitespace-nowrap'), hx_delete=reset_avatar,
                       hx_confirm='Remove your avatar?', hx_target='#identity-settings', hx_swap='outerHTML'),
                cls='w-48 shrink-0 flex flex-col items-center gap-3'),
            Form(
                LabelInput('Nickname', name='name', value=u.name, required=True),
                Div(
                    FormLabel('Avatar', cls='block'),
                    Div(
                        Div(fh.Input(type='file', name='file', accept='image/*', id='avatar-file',
                                     onchange=AVATAR_PICKED_JS),
                            Button('Choose image', cls=(ButtonT.default, 'w-full justify-start'),
                                   submit=False, tabindex='-1'),
                            cls='w-full js-upload min-w-0 sm:max-w-xs', uk_form_custom=True),
                        Span('No file chosen', id='avatar-file-name', cls=(TextT.muted, 'min-w-0 truncate')),
                        cls='flex flex-col sm:flex-row sm:items-center gap-3'),
                    cls='space-y-2'),
                id='profile-form', hx_post=save_profile, hx_encoding='multipart/form-data',
                hx_target='#identity-settings', hx_swap='outerHTML',
                cls='min-w-0 flex-1 space-y-5'),
            cls='flex flex-col sm:flex-row gap-6 items-start'),
        id='identity-settings', cls='mg-settings-section', data_ui='identity-settings')


def CustomCssSettings() -> FT:
    themes = (
        ('christmas', 'Christmas', 'Candy canes, frosted glass & snowfall'),
        ('sakura', 'Sakura', 'Blossoms, paper & a sushi countdown'),
        ('autumn-grove', 'Autumn Grove', 'Golden woodland & drifting leaves'),
        ('deep-sea', 'Deep Sea', 'Bioluminescence & a diving instrument'),
        ('evangelion', 'Evangelion', 'Reactive A.T. field & a NERV clock'),
        ('retro', 'Retro Web', 'Pixel stars & an arcade countdown'),
    )

    return Card(
        H3('Themes & atmosphere'),
        P('Pick a world for your next game night. Each theme has its own scenery, details, and timer. '
          'Your choices stay in this browser.', cls=TextT.muted),
        Div(
            Div(*[
                fh.Button(
                    Span(Span(cls='mg-theme-preview-art'), cls=f'mg-theme-preview mg-theme-preview-{slug}',
                         aria_hidden='true'),
                    Span(Strong(name), Small(description), cls='mg-theme-choice-label'),
                    type='button', cls='mg-theme-choice', data_theme_choice=slug,
                    onclick=f"loadCustomCssTemplate('/static/styles/themes/{slug}.css', '{name}')")
                for slug, name, description in themes
            ], cls='mg-theme-gallery'),
            Div(
                FormLabel('Template', fr='custom-css-template', cls='block'),
                fh.Select(
                    fh.Option('Choose a template…', value='', selected=True),
                    *[fh.Option(name, value=f'/static/styles/themes/{slug}.css') for slug, name, _ in themes],
                    id='custom-css-template', cls='uk-select w-full sm:max-w-sm',
                    onchange="if (this.value) { loadCustomCssTemplate(this.value, this.options[this.selectedIndex].text); this.value = ''; }"),
                P('Choose a theme to preview it here, then press Save changes to keep it. '
                  'You can edit its CSS below.',
                  cls=TextT.muted),
                cls='space-y-2'),
            Div(
                CheckboxX(id='custom-css-enabled', cls='shrink-0'),
                FormLabel('Enable custom CSS', fr='custom-css-enabled', cls='m-0 cursor-pointer'),
                cls='flex items-center gap-2'),
            ThemeEffectSettings(),
            Details(
                Summary('Customize theme CSS', cls='cursor-pointer font-semibold'),
                P('Start with a theme, then change its colors, textures, and timer styles.',
                  cls=TextT.muted),
                TextArea(id='custom-css-editor', rows=20, spellcheck='false',
                         placeholder='html:not(.dark) {\n  --primary: 350 70% 35%;\n}\n\nhtml.dark {\n  --primary: 350 70% 75%;\n}',
                         cls='w-full resize-y font-mono whitespace-pre'),
                Button('Clear CSS', type='button', onclick='clearCustomCss()'),
                cls='mg-theme-editor space-y-3'),
            P(id='custom-css-error', cls='text-destructive', role='alert'),
            P(id='custom-css-status', cls=TextT.muted, role='status'),
            cls='space-y-4'),
        cls='mg-settings-section', data_ui='custom-css-settings')


def ThemeEffectSettings() -> FT:
    options = (
        ('effects', 'Background effects', 'Snow, petals, leaves, bubbles, and the A.T. field.'),
        ('interactive', 'Interactive backgrounds', 'Let the A.T. field respond to your pointer.'),
        ('mascot', 'Christmas companion', 'A little festive visitor. Click her for a snowy surprise.'),
        ('timers', 'Themed timers', 'Use each theme’s timer design during a round.'),
    )

    return Div(
        H4('Make it yours'),
        Div(*[
            fh.Label(
                CheckboxX(id=f'theme-{key}', data_theme_preference=key, cls='shrink-0',
                          onchange='saveThemePreferences()'),
                Span(Strong(title), Small(description), cls='mg-theme-option-label'),
                cls='mg-theme-option')
            for key, title, description in options
        ], cls='mg-theme-options'),
        Div(
            fh.Label('Motion', fr='theme-motion'),
            fh.Select(
                fh.Option('Follow device setting', value='system'),
                fh.Option('Animate', value='full'),
                fh.Option('Still', value='reduced'),
                id='theme-motion', cls='uk-select', onchange='saveThemePreferences()'),
            fh.Label('Amount of decoration', fr='theme-density'),
            fh.Input(type='range', min=10, max=100, step=10, value=60, id='theme-density',
                     cls='uk-range', oninput='saveThemePreferences()'),
            cls='mg-theme-adjustments'),
        P('These controls apply immediately. “Still” also disables animated theme decorations.', cls=TextT.muted),
        cls='mg-theme-preferences space-y-4')


def SettingsSaveBar():
    return Div(
        Button('Save changes', cls=(ButtonT.primary, 'whitespace-nowrap'), type='submit', form='profile-form',
               onclick='if (!saveCustomCss()) event.preventDefault()',
               _="""on htmx:afterRequest from body
                    if event.detail.successful put 'Saved.' into #settings-status
                    else put 'Could not save. Try again.' into #settings-status"""),
        P(id='settings-status', cls=TextT.muted, role='status'),
        cls='mg-settings-save flex items-center gap-3', data_ui='settings-save')
