"""Run with:  python -m pytest tests   (no API keys or network needed)"""
import os
import sys
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from streamlit.testing.v1 import AppTest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ["GROQ_API_KEY"] = os.environ["TAVILY_API_KEY"] = "dummy"

import agents  # noqa: E402
import tools  # noqa: E402


def fake_agent(text=None, error=None):
    def invoke(_):
        if error:
            raise error
        return {"messages": [SimpleNamespace(content=text)]}
    return lambda: SimpleNamespace(invoke=invoke)


def click_run(topic="bicycles"):
    at = AppTest.from_file(os.path.join(ROOT, "app.py"), default_timeout=30).run()
    at.text_input[0].set_value(topic)
    return at.button[0].click().run()


def page(at):
    return "\n".join(m.value for m in at.markdown)


def test_pipeline_error_is_still_visible_after_rerun():
    with patch("agents.build_search_agent", fake_agent(error=RuntimeError("model gone"))):
        at = click_run()
    assert any("model gone" in e.value for e in at.error)
    assert at.session_state.running is False
    assert not at.button[0].disabled


def test_error_clears_on_next_successful_run():
    with patch("agents.build_search_agent", fake_agent(error=RuntimeError("model gone"))):
        at = click_run()
    chain = lambda text: SimpleNamespace(invoke=lambda _: text)  # noqa: E731
    with patch("agents.build_search_agent", fake_agent("found <b>it</b>")), \
         patch("agents.build_reader_agent", fake_agent("scraped")), \
         patch("agents.writer_chain", chain("the report")), \
         patch("agents.critic_chain", chain("Score: 7 / 10\nfine")):
        at.text_input[0].set_value("bicycles")
        at.button[0].click().run()
    assert not at.error
    html = page(at)
    assert "found &lt;b&gt;it" in html and "the report" in html and ">7/10<" in html
    assert "Waiting for its turn" not in html


def test_empty_topic_warns():
    assert "Type a topic" in click_run("  ").warning[0].value


def test_web_search_missing_key(monkeypatch):
    monkeypatch.setenv("TAVILY_API_KEY", "")
    with pytest.raises(RuntimeError, match="TAVILY_API_KEY"):
        tools.web_search.invoke("x")


def test_web_search_rate_limit_and_empty():
    from tavily.errors import UsageLimitExceededError
    with patch("tavily.TavilyClient.search", side_effect=UsageLimitExceededError("429")):
        with pytest.raises(RuntimeError, match="limit"):
            tools.web_search.invoke("x")
    with patch("tavily.TavilyClient.search", return_value={"results": []}):
        assert "No results" in tools.web_search.invoke("x")


def test_scrape_url_reports_http_errors():
    import requests
    resp = requests.Response()
    resp.status_code, resp._content = 403, b"<p>Access denied</p>"
    with patch("requests.get", return_value=resp):
        assert "could not scrape" in tools.scrape_url.invoke("https://example.com")


def test_reader_gets_urls_even_when_summary_hides_them():
    result = {"messages": [
        SimpleNamespace(type="tool", content="Title: A\nURL: https://a.example\nSnippet: x"),
        SimpleNamespace(type="ai", content="long summary " * 200 + "https://late.example"),
    ]}
    assert "https://a.example" in agents.reader_request("bikes", result)


def test_rate_limit_message_is_friendly_and_hides_org_id():
    error = RuntimeError("429 in organization org_secret123")
    error.status_code = 429
    with patch("agents.build_search_agent", fake_agent(error=error)):
        at = click_run()
    assert "usage limit" in at.error[0].value
    assert "org_secret123" not in at.error[0].value + at.code[0].value
