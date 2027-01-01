"""A model server whose replies follow what the owner's messages say: `DO<number> [[tool, {arguments}], ...]`. One
call with each reply, then a long pause. It also answers the questions of setup's test of a server."""
import json
import re
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

DO = re.compile(r"DO(\d+) (\[\[.*?\]\])(?=\s|$)", re.DOTALL)
done, lock, busy, most = {}, threading.Lock(), 0, 0
LOG = open(sys.argv[2], "a", encoding="utf-8", buffering=1)


def words(message):
    content = message.get("content") or ""
    return content if isinstance(content, str) else "\n".join(p.get("text") or "" for p in content)


def decide(body):
    """(thinking, text, calls)"""
    messages = body["messages"]
    tools = [t["function"]["name"] for t in body.get("tools") or []]
    everything = "\n".join(words(m) for m in messages)
    last = words(messages[-1])
    if "no tools are offered for it" in last:
        return "", "Notes of the first context.", []
    if "connection_check" in tools:
        return "", "", [("connection_check", {"value": "ready"})]
    if not tools or "secret word" in last:
        if found := re.findall(r"secret word is (\w+)", everything):
            return "", found[-1], []
        if "17 times 23" in last:
            return "Seventeen times twenty is 340 and seventeen times three is 51.", "391", []
        if "Count from 1" in last:
            return "", "\n".join(map(str, range(1, 501))), []
        if not tools:
            return "", "Yes. A new context can begin.", []
    since = messages[max((n for n, m in enumerate(messages) if m["role"] == "assistant"), default=-1) + 1:]
    if "shell" in tools and re.search(r"post: \d+ unread", "\n".join(words(m) for m in since)):
        return "There is a message.", "", [("shell", {"command": "for n in $(post | awk '$NF==\"new\"{print $1}'); do post read $n; done"})]
    told = "\n".join(words(m) for m in messages if m["role"] not in ("assistant", "system")[:1])
    for number, given in DO.findall(told):
        try:
            steps = json.loads(given)
        except ValueError:
            continue
        with lock:
            at = done.get(number, 0)
            if at < len(steps):
                done[number] = at + 1
                name, arguments = steps[at]
                if name == "BIG":  # (as if the context were full: the next reply is its last)
                    return "", "BIG", [("archive_search", {"query": "anything"})]
                return "I do what stands there.", "", [(name, arguments)]
    return "Nothing is left to do.", "", [("pause", {"minutes": 30})]


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.0"

    def log_message(self, *_):
        pass

    def answer(self, status, value):
        data = json.dumps(value).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path == "/v1/models":
            return self.answer(200, {"object": "list", "data": [{"id": "puppet", "object": "model", "context_length": 65536}]})
        if self.path == "/state":
            return self.answer(200, {"done": done, "most_at_once": most})
        return self.answer(404, {"error": "no"})

    def do_POST(self):
        global busy, most
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if self.path == "/forget":
            most = busy
            return self.answer(200, {})
        if self.path != "/v1/chat/completions":
            return self.answer(404, {"error": "no"})
        with lock:
            busy += 1
            most = max(most, busy)
        try:
            self.stream(body)
        except OSError:
            pass
        finally:
            with lock:
                busy -= 1

    def stream(self, body):
        thinking, text, calls = decide(body)
        LOG.write(json.dumps({"at": time.time(), "messages": len(body["messages"]), "last": words(body["messages"][-1])[-600:],
                              "roles": [m["role"] for m in body["messages"]][-6:], "calls": calls, "text": text[:80]}) + "\n")
        size = sum(len(words(m)) for m in body["messages"]) // 3 + len(json.dumps(body.get("tools") or [])) // 4 + 1
        size = 52000 if text == "BIG" else size
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.end_headers()

        def send(delta, finish=None, **more):
            choices = [{"index": 0, "delta": delta, "finish_reason": finish}] if delta is not None else []
            self.wfile.write(f"data: {json.dumps({'id': 'x', 'object': 'chat.completion.chunk', 'model': 'puppet', 'choices': choices, **more})}\n\n".encode())
            self.wfile.flush()

        send({"role": "assistant"})
        if body.get("tools"):
            time.sleep(1.5)  # (long enough for two to answer at the same time)
        for piece in re.findall(r"\S+\s*", thinking):
            send({"reasoning_content": piece})
        for piece in re.findall(r"\S+\s*", text):
            send({"content": piece})
            time.sleep(0.002)
        for index, (name, arguments) in enumerate(calls):
            send({"tool_calls": [{"index": index, "id": f"call_{time.time_ns()}", "type": "function", "function": {"name": name, "arguments": json.dumps(arguments)}}]})
        send({}, "tool_calls" if calls else "stop")
        send(None, usage={"prompt_tokens": size, "completion_tokens": 20, "total_tokens": size + 20})
        self.wfile.write(b"data: [DONE]\n\n")


ThreadingHTTPServer(("127.0.0.1", int(sys.argv[1])), Handler).serve_forever()
