"""Build the standalone catalog or check its exact bytes."""
import argparse
from html import escape
from urllib.parse import quote

from tools.validate import ROOT, builder, frontmatter

OUTPUT = ROOT / "docs/index.html"


def card(path, fields, category, tags):
    name = escape(fields["name"])
    title = escape(fields.get("displayName", fields["name"]))
    detail = escape(fields["description"])
    href = "../" + quote(path.as_posix())
    labels = "".join(f"<li>{escape(tag)}</li>" for tag in tags)
    return f"""<article>
  <small>{escape(category)}</small>
  <h2>{title}</h2>
  <code>{name}</code>
  <p>{detail}</p>
  <ul>{labels}</ul>
  <a href="{href}">Read SKILL.md →</a>
</article>"""


def generate():
    manifest = builder._read_manifest()
    plugin = manifest["openai_manifest"]
    cards = []
    for source in sorted((ROOT / "skills").rglob("SKILL.md")):
        path = source.relative_to(ROOT)
        fields = frontmatter(source.read_text(encoding="utf-8"))
        if path.as_posix() == manifest["source_of_truth"]:
            category = plugin["interface"]["category"]
            tags = plugin["keywords"]
        else:
            category = fields.get("category", "Uncategorized")
            tags = [tag.strip() for tag in fields.get("tags", "").split(",") if tag.strip()]
        cards.append(card(path, fields, category, tags))
    return PAGE.replace("<!-- cards -->", "\n".join(cards)).encode()


PAGE = """<!doctype html>
<html lang="en">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Skill catalog · 九启 AI Skills</title>
<style>
* { box-sizing: border-box }
body { margin: auto; max-width: 980px; padding: 6vh 5%; color: #142f34;
       background: #f3f6f4; font: 1rem/1.6 system-ui,sans-serif }
header { border-bottom: 1px solid #bdceca; padding-bottom: 1rem; font-weight: 700 }
h1 { font-size: clamp(2rem,6vw,3.7rem); letter-spacing: -.05em; margin: .6em 0 }
form, ul { display: flex; gap: .8rem; flex-wrap: wrap }
label { flex: 1 1 9rem; font-size: .88rem; font-weight: 600 }
label:first-child { flex-grow: 3 }
input, select, button { display: block; margin-top: .3rem; width: 100%; height: 3rem;
  border: 1px solid #98b2af; background: white; border-radius: .5rem; padding: 0 .8rem;
  color: inherit; font: 1rem system-ui,sans-serif }
button { width: auto; align-self: end; background: #075b68; color: white; cursor: pointer }
article { background: white; padding: clamp(1rem,4vw,2rem); border-radius: 1rem;
          border: 1px solid #d4e1de; margin-bottom: 1rem; overflow-wrap: anywhere }
small, a { color: #075b68; font-weight: 700 }
h2 { margin: .4rem 0 0 }
code, #count { color: #496467 }
ul { padding: 0; list-style: none; margin-bottom: 1.6rem }
li { background: #e5f4ee; border-radius: 1rem; padding: .15rem .8rem; font-size: .9rem }
a { text-underline-offset: .25rem }
</style>
<header>九启 AI Skills</header>
<main>
<h1>Skill catalog</h1>
<form>
  <label>Search<input type="search" placeholder="Name, description or tag"></label>
  <label>Category<select id="category"><option value="">All categories</option></select></label>
  <label>Tag<select id="tag"><option value="">All tags</option></select></label>
  <button type="reset">Reset</button>
</form>
<p id="count" role="status"></p>
<!-- cards -->
</main>
<script>
const form = document.querySelector('form');
const search = form.querySelector('input');
const category = document.querySelector('#category');
const tag = document.querySelector('#tag');
const skills = Array.from(document.querySelectorAll('article'), card => ({
  card,
  text: card.textContent.toLowerCase(),
  category: card.querySelector('small').textContent,
  tags: Array.from(card.querySelectorAll('li'), item => item.textContent)
}));
function options(select, values) {
  for (const value of [...new Set(values)].sort()) {
    select.add(new Option(value, value));
  }
}
options(category, skills.map(skill => skill.category));
options(tag, skills.flatMap(skill => skill.tags));
function filter() {
  const query = search.value.trim().toLowerCase();
  let visible = 0;
  for (const skill of skills) {
    skill.card.hidden = !skill.text.includes(query)
      || (category.value !== '' && category.value !== skill.category)
      || (tag.value !== '' && !skill.tags.includes(tag.value));
    if (!skill.card.hidden) visible++;
  }
  document.querySelector('#count').textContent = visible
    ? visible + (visible === 1 ? ' skill' : ' skills') : 'No matches. Try another search or reset.';
}
form.addEventListener('submit', event => event.preventDefault());
form.addEventListener('input', filter);
form.addEventListener('reset', () => requestAnimationFrame(filter));
filter();
</script>
</html>
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    payload = generate()
    if args.check:
        if not OUTPUT.is_file() or OUTPUT.read_bytes() != payload:
            raise SystemExit("Catalog stale. Run python3 -m tools.generate_catalog")
        print("catalog_match=true")
    else:
        OUTPUT.parent.mkdir(exist_ok=True)
        OUTPUT.write_bytes(payload)


if __name__ == "__main__":
    main()
