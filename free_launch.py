"""Free-tier, synthetic-only app connectivity server; no external model calls."""
import os, re, hmac
from cryptography.fernet import Fernet

# Only a SHA-256 digest of a high-entropy device token is stored in Render.
def configure():
    pin = os.environ.get('DUO_DEVICE_SHA256', '')
    if not re.fullmatch('[0-9a-f]{64}', pin):
        raise ValueError('Configure DUO_DEVICE_SHA256 in Render before starting')
    os.environ['DUO_DB'] = '/tmp/duo-connectivity.sqlite'
    os.environ['DUO_DATA_KEY'] = Fernet.generate_key().decode('ascii')
    return pin

def make_handler(server, pin):
    class TestHandler(server.Handler):
        def owner(self):
            header = self.headers.get('Authorization', '')
            if not re.fullmatch(r'Bearer [A-Za-z0-9_-]{43}', header) or not hmac.compare_digest(server.tokenhash(header[7:]), pin):
                raise server.RequestError(401, 'Invalid device code')
            return 'test-device'
        def run(self):
            try:
                if self.command == 'GET' and self.path == '/v1/health':
                    return self.send_json(200, {'ok': True})
                self.owner()
                if self.command == 'GET' and self.path == '/v1/identities':
                    return self.send_json(200, {'identities': server.public_profiles()})
                if self.path == '/v1/memory' and self.command == 'GET':
                    return self.send_json(200, {'revision': 0, 'text': ''})
                if self.path == '/v1/memory':
                    return self.send_json(403, {'error': 'Notebook upload disabled in free connectivity test'})
                m = re.fullmatch(r'/v1/chat/([a-z][a-z0-9_-]{0,39})', self.path)
                if m and m[1] in {x['id'] for x in server.public_profiles()}:
                    if self.command == 'GET':
                        return self.send_json(200, {'messages': []})
                    if self.command == 'POST':
                        data = self.body()
                        if data.get('snapshot') is not None or data.get('include_notebook') is True:
                            raise server.RequestError(403, 'Camera and notebook uploads disabled')
                        if not isinstance(data.get('message'), str) or data['message'].strip().upper() != 'TEST':
                            raise server.RequestError(400, 'Send only TEST during connectivity trial')
                        reply = 'Connection successful. This is a synthetic test, not an AI response.'
                        return self.send_json(200, {'reply': reply, 'messages': [{'role':'user','content':'TEST'},{'role':'assistant','content':reply}]})
                return self.send_json(404, {'error':'Unknown route'})
            except server.RequestError as e:
                self.send_json(e.status, {'error':e.message})
            except (ValueError, UnicodeError):
                self.send_json(400, {'error':'Invalid data'})
            except (BrokenPipeError, ConnectionResetError, TimeoutError):
                pass
        do_GET = do_PUT = do_POST = run
    return TestHandler

if __name__ == '__main__':
    pin = configure()
    import server
    with server.ThreadingHTTPServer(('0.0.0.0', int(os.environ.get('PORT','10000'))), make_handler(server,pin)) as http:
        http.serve_forever()
