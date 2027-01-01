"""One call of the Claude API: the real package against a made-up server on this PC."""
import json
import subprocess
import sys

import pytest

from worker.engines import claude_call
from worker.tests.fakeclaude import KEY, MODEL, SENTENCE, FakeClaude

REQUEST = {
    "model": MODEL, "max_tokens": 64000, "system": [{"type": "text", "text": "The rules"}],
    "messages": [{"role": "user", "content": [
        {"type": "document", "title": "/desk/a.txt", "source": {"type": "text", "media_type": "text/plain", "data": "৳5,000"}},
        {"type": "text", "text": "Go"}]}],
    "output_config": {"effort": "high", "format": {"type": "json_schema", "schema": {
        "type": "object", "properties": {"a": {"type": "string"}}, "required": ["a"], "additionalProperties": False}}}}


@pytest.fixture
def api():
    with FakeClaude() as api:
        yield api


def call(api, **change):
    done = claude_call.call(KEY, api.url, {**REQUEST, **change})
    assert SENTENCE not in json.dumps(done) and KEY not in json.dumps(done)  # G2.2, G3.3
    return done


def test_a_whole_answer_comes_back_with_its_tokens(api):
    api.say('{"a": "৳5,000"}')
    assert call(api) == {"answer": {"model": MODEL, "stop": "end_turn", "category": None, "text": '{"a": "৳5,000"}',
                                    "input_tokens": 13, "output_tokens": 25}}


def test_the_request_goes_out_as_it_came_in(api):
    api.say()
    call(api)
    [(path, headers, body)] = api.calls
    assert path == "/v1/messages" and body == {**REQUEST, "stream": True}
    assert [name for name, value in headers.items() if KEY in value] and "anthropic-beta" not in map(str.lower, headers)


@pytest.mark.parametrize("stop, category", [
    ("refusal", "cyber"), ("refusal", None), ("max_tokens", None), ("model_context_window_exceeded", None),
    ("schema_enforcement_failed", None)])
def test_each_stop_reason_comes_back(api, stop, category):
    api.say(stop=stop, category=category)
    answer = call(api)["answer"]
    assert (answer["stop"], answer["category"]) == (stop, category)


@pytest.mark.parametrize("cut", ["half", "lost", "empty"])
def test_a_stream_that_ends_too_early_is_a_lost_connection(api, cut):
    api.say('{"a": "b"}', cut=cut)
    assert list(call(api)["failed"]) == ["lost"]


def test_a_server_that_falls_silent_is_a_lost_connection(api, monkeypatch):
    monkeypatch.setattr(claude_call, "SILENCE_S", 0.4)
    api.hold(pings=False)
    assert list(call(api)["failed"]) == ["lost"]


def test_no_server_is_a_lost_connection():
    with FakeClaude() as api:
        gone = api.url
    assert list(claude_call.call(KEY, gone, REQUEST)["failed"]) == ["lost"]


@pytest.mark.parametrize("key", [KEY + "\n" + KEY, KEY + "\r\n" + KEY, KEY + "\x07" + KEY, KEY + "\x7f" + KEY])
def test_a_broken_key_is_a_setup_failure_before_anything_is_sent(api, key):
    """Not a lost connection: waiting does not mend it, and the owner has to know."""
    api.say()
    assert claude_call.call(key, api.url, REQUEST) == {"failed": {"setup": "key"}}
    assert api.calls == []


@pytest.mark.parametrize("url", [
    "api.anthropic.com", "htp://api.anthropic.com", "https://", "", "https://api anthropic.com",
    "https://api.anthropic.com:x", "https://api.anth\nropic.com", "https://[::1", "{server}/a b"])
def test_a_broken_address_is_a_setup_failure_before_anything_is_sent(api, url):
    api.say()
    assert claude_call.call(KEY, url.format(server=api.url), REQUEST) == {"failed": {"setup": "url"}}
    assert api.calls == []


def test_spaces_and_line_breaks_around_the_key_and_the_address_do_no_harm(api):
    api.say()
    assert "answer" in claude_call.call(f" {KEY}\r\n", f"\n {api.url} \n", REQUEST)
    [(path, headers, _)] = api.calls
    assert path == "/v1/messages" and [value for value in headers.values() if KEY in value] == [f"Bearer {KEY}"]


@pytest.mark.parametrize("status, kind, code, retry_after", [
    (429, "rate_limit_error", None, "7"), (429, "rate_limit_error", "enforced_spend_limit_reached", None),
    (529, "overloaded_error", None, None), (500, "api_error", None, None), (504, "timeout_error", None, None),
    (400, "invalid_request_error", None, None), (401, "authentication_error", None, None),
    (402, "billing_error", None, None), (404, "not_found_error", None, None)])
def test_an_error_comes_back_after_one_try(api, status, kind, code, retry_after):
    api.fail(status, kind, code, retry_after)
    assert call(api) == {"failed": {"status": status, "type": kind, "code": code, "retry_after": retry_after}}
    assert len(api.calls) == 1


def test_an_error_inside_the_answer_has_only_its_type(api):
    api.error_inside("overloaded_error")
    assert call(api) == {"failed": {"status": 200, "type": "overloaded_error", "code": None, "retry_after": None}}


def test_a_page_of_a_proxy_is_an_error_without_a_type(api):
    api.page(502)
    assert call(api) == {"failed": {"status": 502, "type": None, "code": None, "retry_after": None}}


def test_the_key_does_not_follow_a_redirect(api):
    api.page(302, [("Location", f"{api.url}/elsewhere")])
    api.say()
    assert call(api)["failed"]["status"] == 302 and len(api.calls) == 1


def run(**task):
    """The same as a program: JSON in, JSON out."""
    return subprocess.run([sys.executable, "-P", "-X", "utf8", claude_call.__file__], input=json.dumps(task),
                          capture_output=True, text=True, encoding="utf-8", timeout=60)


def test_as_a_program_it_reads_and_writes_json(api):
    api.say('{"a": "৳5,000"}')
    done = run(key=KEY, url=api.url, request=REQUEST)
    assert done.returncode == 0 and json.loads(done.stdout)["answer"]["text"] == '{"a": "৳5,000"}'
    assert api.calls[0][2] == {**REQUEST, "stream": True}


def test_as_a_program_it_does_not_show_a_broken_key(api):
    done = run(key=f"{KEY}\n{KEY}", url=api.url, request=REQUEST)
    assert json.loads(done.stdout) == {"failed": {"setup": "key"}}
    assert KEY not in done.stdout and KEY not in done.stderr and api.calls == []


def test_a_crash_names_its_kind_and_nothing_else(api):
    done = run(key=KEY, url=api.url, request={**REQUEST, "modell": SENTENCE})
    assert json.loads(done.stdout) == {"failed": {"crash": "TypeError"}}
    assert SENTENCE not in done.stderr and KEY not in done.stderr and api.calls == []
