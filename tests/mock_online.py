"""A fake OpenAI-style service for the tests: /<name>/models and /<name>/chat/completions."""

import http.server
import json
import threading

MODELS = {
    "gemini": ["models/gemini-9.9-pro", "models/gemini-9.9-flash", "models/gemini-9.8-flash",
               "models/gemini-9.9-flash-preview-tts", "models/text-embedding-9"],
    "groq": ["llama-3.3-70b-versatile", "openai/gpt-oss-120b", "whisper-large-v3"],
}
# model -> (status, body): how that model fails. "empty" = answers with nothing. A count limits how often.
FAIL = {"gemini-9.9-flash": (404, '{"error": {"message": "This model models/gemini-9.9-flash is no longer available to new users."}}')}
FAIL_TIMES = {}    # model -> how many more times to fail (missing = always)
SEEN = []          # (provider, kind, model, last message)


class H(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, code, obj):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(body)

    def _who(self):
        name = self.path.strip("/").split("/")[0]
        if self.headers.get("Authorization", "") != f"Bearer good-{name}":
            self._send(401, {"error": {"message": "Invalid API key"}})
            return None
        return name

    def do_GET(self):
        name = self._who()
        if name:
            self._send(200, {"data": [{"id": m} for m in MODELS.get(name, [])]})

    def do_POST(self):
        name = self._who()
        if not name:
            return
        req = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        system = req["messages"][0]["content"] if req["messages"][0]["role"] == "system" else ""
        last = req["messages"][-1]["content"]
        judging = "Several AI models answered" in system
        SEEN.append((name, "judge" if judging else "ask", req["model"], last))
        bad = FAIL.get(req["model"])
        if bad and FAIL_TIMES.get(req["model"], 1) > 0:
            if req["model"] in FAIL_TIMES:
                FAIL_TIMES[req["model"]] -= 1
            if bad == "slow":
                import time
                time.sleep(4)
                return self._send(200, {"choices": [{"message": {"role": "assistant", "content": "late"}}]})
            if bad == "empty":
                return self._send(200, {"choices": [{"message": {"role": "assistant", "content": ""}, "finish_reason": "stop"}]})
            body = bad[1].encode()
            self.send_response(bad[0])
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(body)
            return
        if "single word: ready" in last:
            text = "ready"
        elif judging:
            text = "Best: 42.\nAgreement: both said 42."
        else:
            text = f"{name} thinks the answer is 42."
        self._send(200, {"choices": [{"message": {"role": "assistant", "content": text}}]})


def start(port=11600):
    s = http.server.ThreadingHTTPServer(("127.0.0.1", port), H)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    return f"http://127.0.0.1:{port}"
