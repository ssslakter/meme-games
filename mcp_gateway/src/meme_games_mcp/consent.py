"""Script-free HTML for the separately hosted MCP gateway."""
from html import escape


def ConsentPage(nonce: str, failed: bool = False) -> str:
    error_attrs = ' aria-invalid="true" aria-describedby="key-error"' if failed else ''
    error_message = '<p id="key-error" role="alert">Incorrect access key. Try again.</p>' if failed else ''
    return f'''<!doctype html>
<html lang="en">
  <head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>Connect ChatGPT · Meme Games</title>
    <style>{CONSENT_CSS}</style>
  </head>
  <body>
    <main>
      <strong>Meme Games</strong>
      <h1>Connect ChatGPT?</h1>
      <p>ChatGPT will have its own player in lobbies that allow agents.</p>
      <ul>
        <li>Read game state and take turns.</li>
        <li>Read chat and send messages.</li>
        <li>Browse public word packs and publish or edit its own.</li>
      </ul>
      <form method="post" enctype="application/x-www-form-urlencoded">
        <input type="hidden" name="nonce" value="{escape(nonce, quote=True)}">
        <label>Access key from your server operator
          <input type="password" name="key" required autocomplete="current-password"{error_attrs}>
        </label>
        {error_message}
        <div>
          <button type="submit" name="decision" value="allow">Allow access</button>
          <button type="submit" name="decision" value="deny" formnovalidate>Cancel</button>
        </div>
      </form>
    </main>
  </body>
</html>
'''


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
