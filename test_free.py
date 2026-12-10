import os, unittest, json, threading, http.client, hashlib
import server, free_launch
class Test(unittest.TestCase):
    def test_auth_and_no_storage(self):
        token='A'*43
        H=free_launch.make_handler(server,hashlib.sha256(token.encode()).hexdigest())
        s=server.ThreadingHTTPServer(('127.0.0.1',0),H)
        t=threading.Thread(target=s.serve_forever,daemon=True);t.start()
        def req(m,path,tok=None,body=None):
            c=http.client.HTTPConnection('127.0.0.1',s.server_port,timeout=3)
            try:
                headers={'Content-Type':'application/json'}
                if tok: headers['Authorization']='Bearer '+tok
                c.request(m,path,None if body is None else json.dumps(body),headers)
                r=c.getresponse();return r.status,json.loads(r.read())
            finally:c.close()
        try:
            self.assertEqual(req('GET','/v1/health')[0],200)
            self.assertEqual(req('GET','/v1/identities')[0],401)
            self.assertEqual(req('GET','/v1/identities','B'*43)[0],401)
            self.assertEqual(len(req('GET','/v1/identities',token)[1]['identities']),2)
            self.assertEqual(req('PUT','/v1/memory',token,{'text':'fixture'})[0],403)
            route='/v1/chat/magnafisa_identity'
            self.assertEqual(req('POST',route,token,{'message':'TEST'})[0],200)
            self.assertEqual(req('POST',route,token,{'message':'TEST','snapshot':'x'})[0],403)
            self.assertEqual(req('POST',route,token,{'message':'other'})[0],400)
            self.assertEqual(req('GET',route,token)[1]['messages'],[])
        finally:s.shutdown();s.server_close();t.join()
if __name__=='__main__': unittest.main(verbosity=2)
