"""Kilitli HTML önizlemesi: yanındaki dosyalar içine girer, dışarıya giden hiçbir şey kalmaz."""

from base64 import b64decode, b64encode

from blindlab.core.previews import standalone

FILES = {
    "site/stil/ana.css": b"body { background: url('../img/a.png') } i { background: url(ana.css) }",
    "site/img/a.png": b"png",
    "site/img/b.svg": b"<svg/>",
    "kok.css": b"p { color: red }",
}


def _show(page, name="site/index.html"):
    return standalone(page, name, FILES.get)


def _data(kind, content):
    return f"data:{kind};base64,{b64encode(content).decode()}"


def test_neighbouring_files_are_carried_inside_the_page():
    page = _show('<!doctype html>\n<LINK rel=stylesheet href="stil/ana.css?v=2"><p>ş &amp; x</p>')
    before, after = page.split('<link rel="stylesheet" href="data:text/css;base64,')
    style, rest = after.split('">', 1)
    assert before == "<!doctype html>\n" and rest == "<p>ş &amp; x</p>"
    style = b64decode(style).decode()
    # Kendini çağıran stil sonsuza gitmez.
    assert f"url({_data('image/png', b'png')})" in style and "data:text/css" not in style

    assert _data("text/css", FILES["kok.css"]) in _show('<link rel="stylesheet" href="/kok.css">')
    shown = _show('<b>1</b>\n<img src="img/a.png" alt="a &quot;b">\n<b>2</b>')
    source = _data("image/png", b"png")
    assert shown == f'<b>1</b>\n<img src="{source}" alt="a &quot;b">\n<b>2</b>'
    assert _data("image/svg+xml", b"<svg/>") in _show("<p style=\"background: url('img/b.svg')\">")


def test_alternative_pictures_and_imported_styles_are_carried_too():
    png, svg = _data("image/png", b"png"), _data("image/svg+xml", b"<svg/>")
    page = (
        '<picture><source srcset="yok.webp 1x, img/b.svg 2x"><img srcset="yok.png" src="img/a.png">'
    )
    assert _show(page) == f'<picture><source srcset="{svg}"><img src="{png}">'
    inline = '<img srcset="data:image/png;base64,AA 1x">'
    assert _show(inline) == inline
    assert _show('<video poster="img/a.png">') == f'<video poster="{png}">'

    chain = {
        f"{n}.css": f'@import "{n + 1}.css"; @import url({n + 1}.css);'.encode() for n in range(3)
    }
    files = chain | {"3.css": b'@import "0.css"; p { color: red }'}
    text = standalone('<style>@import "0.css";</style>', "index.html", files.get)
    for _ in range(4):
        text = b64decode(text.split("data:text/css;base64,")[1].split(")")[0]).decode()
    assert text == '@import "0.css"; p { color: red }'
    # Her dosyası sonrakini iki kez çağıran uzun zincir belleği doldurmaz.
    many = {f"{n}.css": f'@import "{n + 1}.css";@import "{n + 1}.css";'.encode() for n in range(60)}
    many["60.css"] = b"x" * (1 << 20)
    assert len(standalone('<link rel="stylesheet" href="0.css">', "a.html", many.get)) < 1 << 30


def test_nothing_points_outside_and_the_rest_stays_as_written():
    links = '<a class="x" href="https://ornek.com">1</a><a href="#alt">2</a>'
    assert _show(links) == '<a class="x" href="#">1</a><a href="#alt">2</a>'
    assert _show('<a xlink:href="b.html">') == '<a xlink:href="#">'
    assert "ornek.com" not in _show('<link rel="preconnect" href="https://ornek.com">')
    odd = (
        "<p>Bozuk <b <i>sayfa &nbsp; <!-- <a href='x'> --> <img src='yok.png'><script>a<b</script>"
    )
    assert _show(odd) == odd
    for address in ("../../../etc/a.png", "file:///etc/a.png", "http://[bozuk/a.png"):
        assert "data:" not in _show(f'<img src="{address}">')
