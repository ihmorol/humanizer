"""One call of the Claude API with Anthropic's own package, as a small program of its own.

claude_api.py starts it, so the worker can stop a call for sure at the time limit (C5): while
Claude thinks, the API sends a ping every few seconds, and each ping starts the package's own time
limit again.

In, on stdin: {"key", "url", "request"} as JSON. So the key is in no variable and on no command
line (G3.1). Out, on stdout: {"answer": ...} or {"failed": ...} as JSON. The sentence of an error
stays here, because it can quote the request (G2.2, G3.3).
"""
import json
import re
import sys

import anthropic
import httpx2

CONNECT_S = 30
SILENCE_S = 120  # the API sends pings, so a longer silence is a lost connection


def broken(key, url):
    """Which of the two can't be used: "key", "url" or None. From the package most of these come back
    as a lost connection or a crash, and then nobody hears that only the owner can fix it. httpx2 reads
    the address, because the package uses it too. A typo in the name of the server is still a lost
    connection: nothing on this PC can tell the two apart."""
    if re.search(r"[\x00-\x1f\x7f]", key):
        return "key"
    try:
        address = httpx2.URL(url)
    except httpx2.InvalidURL:
        return "url"
    if address.scheme not in ("http", "https") or not address.host or " " in url:  # httpx2 turns a space into %20
        return "url"
    return None


def call(key, url, request):
    """Send one request and wait for the whole answer. It never tries again by itself: the package
    would sleep as long as the server says, and the worker's next pass is the second try."""
    key, url = key.strip(), url.strip()
    if which := broken(key, url):
        return {"failed": {"setup": which}}  # never the value itself (G3.3)
    http = anthropic.DefaultHttpxClient(follow_redirects=False, timeout=httpx2.Timeout(SILENCE_S, connect=CONNECT_S))
    with anthropic.Anthropic(api_key=key, base_url=url, max_retries=0, open_telemetry=False, http_client=http) as client:
        try:
            with client.messages.stream(**request) as stream:
                message = stream.get_final_message()
        except anthropic.APIStatusError as err:  # inside a started answer its status is 200
            return {"failed": {"status": err.status_code, "type": err.type, "code": err.error_code,
                               "retry_after": err.response.headers.get("retry-after")}}
        except (anthropic.APIConnectionError, httpx2.TransportError, AssertionError) as err:
            return {"failed": {"lost": type(err).__name__}}  # AssertionError: the stream ended before it started
    if message.stop_reason is None:
        return {"failed": {"lost": "half an answer"}}
    usage = message.usage
    return {"answer": {
        "model": message.model,
        "stop": message.stop_reason,
        "category": getattr(message.stop_details, "category", None),  # why it was refused
        "text": next((block.text for block in reversed(message.content) if block.type == "text"), ""),
        "input_tokens": usage.input_tokens + (usage.cache_creation_input_tokens or 0) + (usage.cache_read_input_tokens or 0),
        "output_tokens": usage.output_tokens}}


def main():
    try:
        done = call(**json.load(sys.stdin))
    except Exception as err:  # its text can hold the key or the document
        done = {"failed": {"crash": type(err).__name__}}
    json.dump(done, sys.stdout)


if __name__ == "__main__":
    main()
