"""Script-free FastHTML components for the separately hosted MCP gateway."""
from fasthtml.common import (
    FT, Body, Button, Div, Form, H1, Head, Html, Input, Label, Li, Main, Meta,
    P, Strong, Style, Title, Ul,
)


def ConsentForm(nonce: str, failed: bool = False) -> FT:
    return Form(
        Input(type='hidden', name='nonce', value=nonce),
        Label('Access key from your server operator',
              Input(type='password', name='key', required=True, autocomplete='current-password',
                    aria_invalid='true' if failed else None, aria_describedby='key-error' if failed else None)),
        P('Incorrect access key. Try again.', id='key-error', role='alert') if failed else None,
        Div(Button('Allow access', type='submit', name='decision', value='allow'),
            Button('Cancel', type='submit', name='decision', value='deny', formnovalidate=True)),
        # FastHTML defaults to multipart. The OAuth endpoints accept URL-encoded forms.
        method='post', enctype='application/x-www-form-urlencoded',
    )


def ConsentPage(nonce: str, failed: bool = False) -> FT:
    return Html(
        Head(
            Meta(charset='utf-8'),
            Meta(name='viewport', content='width=device-width, initial-scale=1'),
            Title('Connect ChatGPT · Meme Games'),
            Style(CONSENT_CSS),
        ),
        Body(Main(
            Strong('Meme Games'),
            H1('Connect ChatGPT?'),
            P('ChatGPT will have its own player in lobbies that allow agents.'),
            Ul(Li('Read game state and take turns.'),
               Li('Read chat and send messages.'),
               Li('Browse public word packs and publish or edit its own.')),
            ConsentForm(nonce, failed),
        )),
        lang='en',
    )


CONSENT_CSS = """
body { margin: 0; padding: 1rem; font: 1rem/1.5 system-ui; color: hsl(205 63% 16%); background: hsl(40 42% 93%) }
main { margin: 8vh auto; max-width: 26rem; padding: 1.5rem; border-radius: 1rem; background: hsl(40 48% 97%) }
h1 { margin: .4rem 0; font-size: 1.75rem }
ul { padding-left: 1.2rem }
li + li { margin-top: .4rem }
input, button { border: 1px solid hsl(40 16% 74%); padding: .65rem .9rem; border-radius: .5rem; font: inherit; color: inherit }
input { display: block; width: 100%; box-sizing: border-box; margin-top: .4rem }
[role=alert] { color: hsl(358 72% 40%) }
form div { display: flex; flex-wrap: wrap; gap: .6rem; margin-top: 1.2rem }
button { cursor: pointer; background: transparent; font-weight: 600 }
button[value=allow] { background: hsl(140 32% 62%); border-color: transparent }
"""
