"""Tiny SPT server API client for tests: call(path, body, session) -> parsed JSON (plain JSON, no zlib)."""
import json, ssl, urllib.request
CTX = ssl.create_default_context(); CTX.check_hostname = False; CTX.verify_mode = ssl.CERT_NONE
def call(path, body=None, session=None, host='https://127.0.0.1:6969'):
    data = json.dumps(body if body is not None else {}).encode()
    req = urllib.request.Request(host + path, data=data, method='POST',
                                 headers={'Content-Type': 'application/json', 'requestcompressed': '0', 'responsecompressed': '0',
                                          **({'Cookie': f'PHPSESSID={session}'} if session else {})})
    with urllib.request.urlopen(req, context=CTX, timeout=120) as r:
        return json.loads(r.read().decode())
