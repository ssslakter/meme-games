from meme_games.core import *
from meme_games.domain import *
from meme_games.domain.user import NAME_MAX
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
    

def css_image(path: str) -> str:
    '''A quoted CSS url() that cannot be closed by the path itself.'''
    safe = ''.join(ch for ch in path if ch not in '"\\\n\r()')
    return f'url("{safe}")'


def AvatarBig(u: User, cls="w-full h-full bg-cover bg-center bg-no-repeat dark:brightness-75", **kwargs):
    return Div(style=f'background-image: {css_image(get_avatar_path(u))}',
               cls=stringify(('mg-avatar-big', cls)), data_avatar_big=u.uid,
               data_ui='avatar-big', **kwargs)


AVATAR_PICKED_JS = (
    "const f = this.files[0];"
    "document.getElementById('avatar-file-name').textContent = f ? f.name : '';"
    # inline handlers run inside `with (document)`, where a bare `URL` is the document's own URL string
    "if (f) document.getElementById('avatar-preview').src = window.URL.createObjectURL(f);"
)


def IdentitySettings(u: User) -> FT:
    from ..routes import reset_avatar, save_profile

    return Card(
        H3('Profile'),
        Form(
            Div(Avatar(u, id='avatar-preview', cls='h-20 w-20 shrink-0 rounded-full object-cover'),
                Div(
                    fh.Label(UkIcon('upload', width=16, height=16), 'Choose image',
                             fh.Input(type='file', name='file', accept='image/*', id='avatar-file',
                                      onchange=AVATAR_PICKED_JS),
                             cls='mg-avatar-upload uk-btn uk-btn-default'),
                    Button('Remove avatar', type='button', cls=(ButtonT.ghost, 'text-sm'),
                           hx_delete=reset_avatar, hx_confirm='Remove your avatar?',
                           hx_target='#identity-settings', hx_swap='outerHTML'),
                    cls='grid min-w-0 gap-1'),
                cls='flex items-center gap-4'),
            Span(id='avatar-file-name', cls=(TextT.muted, 'block truncate text-sm')),
            LabelInput('Nickname', name='name', value=u.name, required=True, maxlength=NAME_MAX),
            id='profile-form', hx_post=save_profile, hx_encoding='multipart/form-data',
            hx_target='#identity-settings', hx_swap='outerHTML', cls='space-y-3'),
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
        Div(H3('Themes'),
            fh.Select(
                fh.Option('Choose a template…', value='', selected=True, disabled=True),
                *[fh.Option(name, value=f'/static/styles/themes/{slug}.css') for slug, name, _ in themes],
                id='custom-css-template', aria_label='Theme template', cls='uk-select',
                onchange='loadCustomCssTemplate(this.value, this.options[this.selectedIndex].text)'),
            cls='mg-template-heading'),
        P('Select a theme to preview it. Save changes to keep it in this browser.', cls=TextT.muted),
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
                CheckboxX(id='custom-css-enabled', cls='shrink-0'),
                FormLabel('Enable custom CSS', fr='custom-css-enabled', cls='m-0 cursor-pointer'),
                cls='flex items-center gap-2'),
            fh.Details(
                fh.Summary(UkIcon('code', width=18, height=18), 'Customize theme CSS',
                           UkIcon('chevron-down', width=18, height=18, cls='mg-editor-caret')),
                Div(
                    TextArea(id='custom-css-editor', rows=14, spellcheck='false', wrap='off',
                             aria_label='Custom CSS', placeholder=':root {\n  --radius: .75rem;\n}',
                             cls='w-full resize-y font-mono'),
                    Button('Clear CSS', type='button', onclick='clearCustomCss()', cls=ButtonT.default),
                    cls='mg-editor-body'),
                cls='mg-theme-editor'),
            P(id='custom-css-error', cls='text-destructive', role='alert'),
            P(id='custom-css-status', cls=TextT.muted, role='status'),
            cls='space-y-4'),
        cls='mg-settings-section', data_ui='custom-css-settings')


def ThemeEffectSettings() -> FT:
    options = (
        ('effects', 'Background effects', 'Snow, petals, leaves, bubbles, and the A.T. field.'),
        ('interactive', 'Interactive backgrounds', 'Let the A.T. field respond to your pointer.'),
        ('companion', 'Companion', 'The animated girl from the 404 page sits in the corner and follows your pointer.'),
        ('timers', 'Themed timers', 'Use each theme’s timer design during a round.'),
    )

    return Div(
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
            fh.Label('Density', fr='theme-density'),
            fh.Input(type='range', min=10, max=100, step=10, value=60, id='theme-density',
                     cls='uk-range', oninput='saveThemePreferences()'),
            cls='mg-theme-adjustments'),
        P('Effects apply immediately.', cls=(TextT.muted, 'text-sm')),
        cls='mg-theme-preferences space-y-4')


def SettingsSaveBar() -> FT:
    return Div(
        Button('Save changes', cls=(ButtonT.primary, 'whitespace-nowrap'), type='submit', form='profile-form',
               onclick='if (!saveCustomCss()) event.preventDefault()',
               _="""on htmx:afterRequest from body
                    if event.detail.successful put 'Saved.' into #settings-status
                    else put 'Could not save. Try again.' into #settings-status"""),
        P(id='settings-status', cls=TextT.muted, role='status'),
        cls='mg-settings-save flex flex-row-reverse items-center gap-3', data_ui='settings-save')
