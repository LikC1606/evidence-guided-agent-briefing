from scripts.extract_arxiv_article_text import ArticleTextExtractor, normalized_text


def test_extracts_only_article_and_uses_math_alttext_once() -> None:
    parser = ArticleTextExtractor()
    parser.feed(
        "<nav>ignore me</nav><article><h1>Title</h1><p>A <math alttext='x+y'>"
        "<annotation>x plus y</annotation></math> result.</p><script>ignore</script></article>"
    )

    text = normalized_text(parser.parts)

    assert "ignore" not in text
    assert "x+y" in text
    assert "x plus y" not in text
    assert text.count("x+y") == 1
