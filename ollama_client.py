import json
import urllib.request


class Ollama:
    """Minimal synchronous client for the local Ollama HTTP API."""

    def __init__(self, model, seed, timeout=180, think=False):
        self.model = model
        self.seed = seed
        self.timeout = timeout
        self.think = think
        self.url = 'http://127.0.0.1:11434'

    def request(self, path, data=None):
        req = urllib.request.Request(
            self.url + path,
            data=json.dumps(data).encode() if data is not None else None,
            headers={'Content-Type': 'application/json'},
        )
        with urllib.request.urlopen(req, timeout=self.timeout) as res:
            return json.load(res)

    def generate_schema(self, prompt, schema, num_predict=512):
        return self.request(
            '/api/generate',
            {
                'model': self.model,
                'prompt': prompt,
                'stream': False,
                'think': self.think,
                'keep_alive': '30m',
                'format': schema,
                'options': {
                    'temperature': 0,
                    'seed': self.seed,
                    'num_predict': num_predict,
                    'num_ctx': 4096,
                },
            },
        )

    def generate(self, prompt, field, kind, num_predict=512):
        schema = {
            'type': 'object',
            'properties': {field: {'type': kind}},
            'required': [field],
            'additionalProperties': False,
        }
        return self.generate_schema(prompt, schema, num_predict=num_predict)


def parse_response(raw, field, kind):
    if raw.get('done') is not True or raw.get('done_reason') == 'length':
        raise ValueError('Incomplete or truncated response')
    value = json.loads(raw['response'])
    if not isinstance(value, dict) or set(value) != {field} or type(value[field]) is not kind:
        raise ValueError('Response does not match requested JSON type')
    return value[field]


def parse_json_object(raw):
    if raw.get('done') is not True or raw.get('done_reason') == 'length':
        raise ValueError('Incomplete or truncated response')
    value = json.loads(raw['response'])
    if not isinstance(value, dict):
        raise ValueError('Response is not a JSON object')
    return value
